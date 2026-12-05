from types import SimpleNamespace

from app.models import Message
from app.services.rag import _extract_and_rewrite_citations, build_search_query, is_hindi_query
from app.services.retrieval import RetrievedPassage


def _fake_passage(idx_id: int, title: str, page: int) -> RetrievedPassage:
    from datetime import date

    return RetrievedPassage(
        chunk_id=idx_id,
        document_id=idx_id,
        doc_key=f"doc-{idx_id}",
        doc_title=title,
        doc_type="technical_spec",
        authority_rank=20,
        date_of_issue=date(2025, 1, 1),
        effective_date=date(2025, 1, 1),
        package="all",
        amends_doc_key=None,
        amends_clause=None,
        page_number=page,
        chunk_type="text",
        clause_number=None,
        content="Sample text",
        table_json=None,
        highlight_rects=[],
    )


def test_verified_citations_strip_hallucinated_references():
    passages = [
        _fake_passage(10, "Technical Spec", 8),
        _fake_passage(20, "Circular 01", 1),
    ]
    # Model writes valid [1], [2] plus an invalid [99] and fake [FakeDoc, p. 999]
    raw = "WMM AIV limit is 24% [2] amending earlier 30% [1]. Ignore [99]."
    cleaned, verified = _extract_and_rewrite_citations(raw, passages)
    assert "[Circular 01, p. 1]" in cleaned
    assert "[Technical Spec, p. 8]" in cleaned
    assert "[99]" not in cleaned
    assert len(verified) == 2
    assert {v["doc_title"] for v in verified} == {"Circular 01", "Technical Spec"}


async def test_followup_query_expansion_and_hindi_detection():
    history = [
        Message(conversation_id=1, role="user", content="What is the compaction test frequency for WMM?"),
        Message(conversation_id=1, role="assistant", content="1 test per 1000 sqm."),
    ]
    expanded, hindi = await build_search_query("and for DBM?", history)
    assert hindi is False
    assert "compaction test frequency" in expanded.lower()
    assert "dbm" in expanded.lower()

    assert is_hindi_query("सबग्रेड के लिए सीबीआर क्या है?") is True
