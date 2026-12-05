from pathlib import Path

from app.services.ingestion import extract_pdf_chunks
from tests.conftest import make_scanned_pdf, make_table_pdf, make_text_pdf


def test_chunking_preserves_page_numbers_and_clauses(tmp_path: Path):
    pdf = make_text_pdf(
        tmp_path / "clauses.pdf",
        pages_lines=[
            ["Clause 4.12.3: WMM Aggregate Impact Value shall not exceed 30%."],
            ["Clause 13.3: Value Engineering proposal entitles Contractor to 50% of verified net savings."],
        ],
    )
    chunks, page_count, ocr_pages = extract_pdf_chunks(pdf)
    assert page_count == 2
    assert ocr_pages == 0

    p1 = [c for c in chunks if c.page_number == 1]
    p2 = [c for c in chunks if c.page_number == 2]
    assert any(c.clause_number == "4.12.3" for c in p1)
    assert any(c.clause_number == "13.3" for c in p2)
    assert all(len(c.highlight_rects) > 0 for c in chunks)


def test_table_kept_together_in_single_chunk(tmp_path: Path):
    headers = ["Layer", "Compaction Freq", "Strength", "Tolerance"]
    rows = [
        ["WMM", "1 test per 1000 sqm", "AIV check", "+/- 10 mm"],
        ["DBM", "1 core per 700 sqm", "Marshall >= 9 kN", "+/- 6 mm"],
        ["BC", "1 core per 700 sqm", "Marshall >= 12 kN", "+/- 4 mm"],
    ]
    pdf = make_table_pdf(tmp_path / "quality_table.pdf", headers, rows)
    chunks, page_count, _ = extract_pdf_chunks(pdf)
    assert page_count == 1
    table_chunks = [c for c in chunks if c.chunk_type == "table"]
    assert len(table_chunks) == 1
    tbl = table_chunks[0]
    assert tbl.table_json is not None
    assert tbl.table_json["headers"] == headers
    assert len(tbl.table_json["rows"]) == 3
    assert "WMM" in tbl.content and "DBM" in tbl.content and "BC" in tbl.content


def test_ocr_runs_on_image_only_scanned_page(tmp_path: Path):
    pdf = make_scanned_pdf(
        tmp_path / "scanned.pdf",
        [
            "Borehole BH-7 Foundation Clearance",
            "Minimum rock socketing depth is 3.5 metres in granite",
        ],
    )
    chunks, page_count, ocr_pages = extract_pdf_chunks(pdf)
    assert page_count == 1
    assert ocr_pages == 1
    assert len(chunks) >= 1
    assert any(c.chunk_type == "ocr" for c in chunks)
    joined = " ".join(c.content.lower() for c in chunks)
    assert "3.5" in joined or "granite" in joined or "bh-7" in joined
