from datetime import date
from pathlib import Path

from sqlalchemy import delete

from app.models import Chunk
from app.services.ingestion import index_document_sync
from app.services.retrieval import retrieve_passages
from tests.conftest import create_and_index_doc, create_user, make_table_pdf, make_text_pdf


def test_latest_rule_wins_and_variant_c_as_on_date(db_session, tmp_path: Path):
    user = create_user(db_session, "ho_amend", "head_office", ["all"])

    base_pdf = make_text_pdf(
        tmp_path / "spec.pdf",
        [["Clause 4.12.3: Aggregate Impact Value for WMM shall not exceed 30% and compaction is 98% MDD."]],
    )
    circ_pdf = make_text_pdf(
        tmp_path / "circ1.pdf",
        [["Circular 01 amends Clause 4.12.3: WMM Aggregate Impact Value tightened from 30% to 24% and compaction 98.5% MDD."]],
    )

    create_and_index_doc(
        db_session,
        "technical-spec",
        "Technical Spec",
        base_pdf,
        doc_type="technical_spec",
        effective=date(2025, 1, 15),
    )
    create_and_index_doc(
        db_session,
        "circular-01",
        "Circular 01",
        circ_pdf,
        doc_type="circular",
        effective=date(2025, 9, 1),
        amends_doc_key="technical-spec",
        amends_clause="4.12.3",
    )

    # Query AFTER circular effective date -> circular wins + both cited in chain
    after = retrieve_passages(
        db_session,
        user,
        "What is the Aggregate Impact Value limit under clause 4.12.3 for WMM?",
        as_on_date=date(2026, 1, 10),
    )
    assert after.is_sufficient is True
    assert len(after.amendment_chains) == 1
    assert after.amendment_chains[0]["latest_circular_title"] == "Circular 01"
    titles_after = {p.doc_title for p in after.passages}
    assert "Technical Spec" in titles_after
    assert "Circular 01" in titles_after

    # Variant C: Query BEFORE circular effective date -> circular must NOT appear
    before = retrieve_passages(
        db_session,
        user,
        "What is the Aggregate Impact Value limit under clause 4.12.3 for WMM?",
        as_on_date=date(2025, 6, 1),
    )
    assert before.is_sufficient is True
    assert before.amendment_chains == []
    titles_before = {p.doc_title for p in before.passages}
    assert "Technical Spec" in titles_before
    assert "Circular 01" not in titles_before


def test_replace_document_purges_old_text_completely(db_session, tmp_path: Path):
    user = create_user(db_session, "admin_rep", "admin", ["all"])
    v1_pdf = make_text_pdf(
        tmp_path / "diversion_v1.pdf",
        [["Clause TD-1.1: Temporary diversion road width shall be 5.5 metres."]],
    )
    doc = create_and_index_doc(db_session, "temp-diversion", "Temporary Diversion Spec", v1_pdf)

    res1 = retrieve_passages(db_session, user, "What is the temporary diversion road width?")
    assert any("5.5 metres" in p.content for p in res1.passages)

    # Replace with v2 where width is 7.0 metres
    v2_pdf = make_text_pdf(
        tmp_path / "diversion_v2.pdf",
        [["Clause TD-1.1: Temporary diversion road width shall be 7.0 metres."]],
    )
    db_session.execute(delete(Chunk).where(Chunk.document_id == doc.id))
    doc.file_path = str(v2_pdf)
    doc.version = 2
    doc.status = "queued"
    db_session.commit()
    index_document_sync(doc.id)

    res2 = retrieve_passages(db_session, user, "What is the temporary diversion road width?")
    joined = " ".join(p.content for p in res2.passages)
    assert "7.0 metres" in joined
    assert "5.5 metres" not in joined


def test_variant_a_exact_clause_lookup_even_with_low_semantic_overlap(db_session, tmp_path: Path):
    user = create_user(db_session, "eng_va", "engineer", ["PKG-1"])
    pdf = make_text_pdf(
        tmp_path / "contract_va.pdf",
        [
            ["Clause 1.1: Definitions and general terms."],
            ["Clause 13.3: Value Engineering proposal entitles Contractor to 50% of verified net savings."],
        ],
    )
    create_and_index_doc(db_session, "contract-va", "Contract Conditions", pdf, doc_type="contract_conditions")

    res = retrieve_passages(db_session, user, "What does clause 13.3 say?")
    assert res.is_sufficient is True
    assert res.exact_clause_requested == "13.3"
    assert res.passages[0].clause_number == "13.3"
    assert "50% of verified net savings" in res.passages[0].content


def test_variant_b_table_row_column_matching(db_session, tmp_path: Path):
    user = create_user(db_session, "eng_vb", "engineer", ["PKG-1"])
    pdf = make_table_pdf(
        tmp_path / "qm_vb.pdf",
        ["Layer", "Compaction Test Freq", "Strength", "Tolerance"],
        [
            ["WMM", "1 test per 1000 sqm", "AIV check", "+/- 10 mm"],
            ["DBM", "1 core per 700 sqm", "Marshall >= 9 kN", "+/- 6 mm"],
        ],
    )
    create_and_index_doc(db_session, "qm-vb", "Quality Manual", pdf, doc_type="quality_manual")

    res = retrieve_passages(db_session, user, "What is the compaction test frequency and Marshall strength for DBM?")
    assert res.is_sufficient is True
    assert len(res.table_matches) >= 1
    matched_rows = res.table_matches[0]["matched_rows"]
    assert any("DBM" in r and "1 core per 700 sqm" in r for r in matched_rows)


def test_variant_d_same_rank_conflict_detection(db_session, tmp_path: Path):
    user = create_user(db_session, "eng_vd", "engineer", ["PKG-1"])
    p_a = make_text_pdf(
        tmp_path / "memo_a.pdf",
        [["Minor bridges in PKG-1 preset expansion joint gap width shall be fixed at 40 mm."]],
    )
    p_b = make_text_pdf(
        tmp_path / "memo_b.pdf",
        [["Minor bridges in PKG-1 preset expansion joint gap width shall be fixed at 50 mm."]],
    )
    create_and_index_doc(
        db_session, "memo-a", "Tech Memo A", p_a, doc_type="minutes", package="PKG-1", issue=date(2026, 2, 10)
    )
    create_and_index_doc(
        db_session, "memo-b", "Tech Memo B", p_b, doc_type="minutes", package="PKG-1", issue=date(2026, 4, 20)
    )

    res = retrieve_passages(db_session, user, "What is the expansion joint gap width for minor bridges in PKG-1?")
    assert res.is_sufficient is True
    assert res.conflict_info is not None
    assert res.conflict_info["detected"] is True
    titles = {pos["doc_title"] for pos in res.conflict_info["positions"]}
    assert titles == {"Tech Memo A", "Tech Memo B"}
