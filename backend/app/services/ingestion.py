import logging
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Optional

import fitz  # PyMuPDF
import pdfplumber
from sqlalchemy import delete

from app.database import SessionLocal
from app.models import Chunk, Document
from app.services.embeddings import embed_texts

logger = logging.getLogger(__name__)

_INDEX_EXECUTOR = ThreadPoolExecutor(max_workers=2, thread_name_prefix="pdf-indexer")

CLAUSE_REGEX = re.compile(
    r"(?:Clause|Sub-Clause|Section)?\s*\b((?:[A-Z]{1,4}-)?\d+(?:\.\d+)+)\b\s*[:.\-–]?",
    re.IGNORECASE,
)


@lru_cache(maxsize=1)
def _get_ocr_engine():
    from rapidocr_onnxruntime import RapidOCR

    return RapidOCR()


@dataclass
class ExtractedChunk:
    page_number: int
    chunk_index: int
    chunk_type: str  # text | table | ocr
    clause_number: Optional[str]
    content: str
    table_json: Optional[dict] = None
    highlight_rects: list[list[float]] = field(default_factory=list)


def _clean_cell(val: Optional[str]) -> str:
    if val is None:
        return ""
    return re.sub(r"\s+", " ", str(val)).strip()


def _format_markdown_table(headers: list[str], rows: list[list[str]]) -> str:
    if not headers and not rows:
        return ""
    cols = headers if headers else [f"Col {i + 1}" for i in range(len(rows[0]))]
    lines = [
        "| " + " | ".join(cols) + " |",
        "| " + " | ".join("---" for _ in cols) + " |",
    ]
    for r in rows:
        padded = r + [""] * max(0, len(cols) - len(r))
        lines.append("| " + " | ".join(padded[: len(cols)]) + " |")
    return "\n".join(lines)


def _extract_clause_number(text: str) -> Optional[str]:
    head = text.strip()[:140]
    m = CLAUSE_REGEX.match(head)
    if m:
        return m.group(1)
    # Also check explicit "Clause X.Y" anywhere near start
    m2 = re.search(r"\b(?:Clause|Sub-Clause)\s+((?:[A-Z]{1,4}-)?\d+(?:\.\d+)+)\b", head, re.IGNORECASE)
    return m2.group(1) if m2 else None


def _split_text_preserving_clauses(text: str, max_chars: int = 900) -> list[str]:
    """Splits page text along clause boundaries first, then paragraph/sentence boundaries."""
    cleaned = re.sub(r"\r\n?", "\n", text).strip()
    if not cleaned:
        return []

    # Insert split marker before Clause headers
    marked = re.sub(
        r"\n(?=(?:Clause|Sub-Clause|Section)\s+(?:[A-Z]{1,4}-)?\d+(?:\.\d+)+)",
        "\n<<<SPLIT>>>",
        cleaned,
        flags=re.IGNORECASE,
    )
    sections = [s.strip() for s in marked.split("<<<SPLIT>>>") if s.strip()]

    chunks: list[str] = []
    for sec in sections:
        if len(sec) <= max_chars:
            chunks.append(sec)
            continue
        # Split long clause by paragraphs or sentences while keeping clause header context
        paras = [p.strip() for p in sec.split("\n\n") if p.strip()]
        buf = ""
        for p in paras:
            if len(buf) + len(p) + 2 <= max_chars:
                buf = f"{buf}\n\n{p}".strip() if buf else p
            else:
                if buf:
                    chunks.append(buf)
                if len(p) <= max_chars:
                    buf = p
                else:
                    sentences = re.split(r"(?<=[.!?])\s+", p)
                    sbuf = ""
                    for s in sentences:
                        if len(sbuf) + len(s) + 1 <= max_chars:
                            sbuf = f"{sbuf} {s}".strip() if sbuf else s
                        else:
                            if sbuf:
                                chunks.append(sbuf)
                            sbuf = s
                    buf = sbuf
        if buf:
            chunks.append(buf)
    return chunks


def _compute_text_highlight_rects(
    fitz_page: fitz.Page, snippet: str, fallback_rects: list[list[float]]
) -> list[list[float]]:
    w = max(fitz_page.rect.width, 1.0)
    h = max(fitz_page.rect.height, 1.0)
    rects: list[list[float]] = []

    # Try searching meaningful phrases from the chunk
    lines = [ln.strip() for ln in snippet.splitlines() if len(ln.strip()) >= 12]
    candidates: list[str] = []
    for ln in lines[:3]:
        words = ln.split()
        if len(words) >= 5:
            candidates.append(" ".join(words[:7]))
        else:
            candidates.append(ln)

    for cand in candidates:
        found = fitz_page.search_for(cand)
        for r in found[:3]:
            rects.append([round(r.x0 / w, 4), round(r.y0 / h, 4), round(r.x1 / w, 4), round(r.y1 / h, 4)])
        if rects:
            break

    if not rects and fallback_rects:
        return fallback_rects[:4]
    return rects


def _point_in_any_box(cx: float, cy: float, boxes: list[tuple[float, float, float, float]]) -> bool:
    for x0, y0, x1, y1 in boxes:
        if x0 - 4 <= cx <= x1 + 4 and y0 - 4 <= cy <= y1 + 4:
            return True
    return False


def extract_pdf_chunks(pdf_path: Path) -> tuple[list[ExtractedChunk], int, int]:
    """
    Extracts text, whole tables (kept in single chunks), and OCR text for image-only pages.
    Returns (chunks, page_count, ocr_pages_count).
    """
    extracted: list[ExtractedChunk] = []
    ocr_pages_count = 0

    fitz_doc = fitz.open(pdf_path)
    plumber_doc = pdfplumber.open(pdf_path)

    try:
        page_count = len(fitz_doc)
        for page_idx in range(page_count):
            page_num = page_idx + 1
            f_page = fitz_doc[page_idx]
            p_page = plumber_doc.pages[page_idx]
            pw = max(f_page.rect.width, 1.0)
            ph = max(f_page.rect.height, 1.0)
            chunk_seq = 0

            # 1. Extract tables as whole, unsplit chunks
            table_bboxes: list[tuple[float, float, float, float]] = []
            try:
                found_tables = p_page.find_tables()
            except Exception:
                found_tables = []

            for tbl in found_tables:
                raw_rows = tbl.extract() or []
                cleaned_rows = [[_clean_cell(c) for c in row] for row in raw_rows if any(_clean_cell(c) for c in row)]
                if len(cleaned_rows) < 2:
                    continue
                headers = cleaned_rows[0]
                data_rows = cleaned_rows[1:]
                md_table = _format_markdown_table(headers, data_rows)
                bbox = tbl.bbox  # (x0, top, x1, bottom)
                table_bboxes.append(bbox)
                norm_rect = [
                    round(bbox[0] / pw, 4),
                    round(bbox[1] / ph, 4),
                    round(bbox[2] / pw, 4),
                    round(bbox[3] / ph, 4),
                ]
                extracted.append(
                    ExtractedChunk(
                        page_number=page_num,
                        chunk_index=chunk_seq,
                        chunk_type="table",
                        clause_number=_extract_clause_number(md_table),
                        content=f"Table (Page {page_num}):\n{md_table}",
                        table_json={"headers": headers, "rows": data_rows},
                        highlight_rects=[norm_rect],
                    )
                )
                chunk_seq += 1

            # 2. Extract narrative text outside table boxes
            blocks = f_page.get_text("blocks") or []
            narrative_parts: list[str] = []
            block_norm_rects: list[list[float]] = []

            for b in sorted(blocks, key=lambda blk: (round(blk[1], 1), round(blk[0], 1))):
                # b = (x0, y0, x1, y1, text, block_no, block_type)
                if len(b) < 5 or (len(b) >= 7 and b[6] != 0):
                    continue
                btxt = str(b[4]).strip()
                if not btxt:
                    continue
                cx = (b[0] + b[2]) / 2.0
                cy = (b[1] + b[3]) / 2.0
                if _point_in_any_box(cx, cy, table_bboxes):
                    continue
                # Skip tiny running page footers like "Page 12"
                if re.fullmatch(r"Page\s+\d+", btxt, re.IGNORECASE):
                    continue
                narrative_parts.append(btxt)
                block_norm_rects.append(
                    [round(b[0] / pw, 4), round(b[1] / ph, 4), round(b[2] / pw, 4), round(b[3] / ph, 4)]
                )

            joined_text = "\n\n".join(narrative_parts).strip()

            # 3. OCR fallback for image-only pages (no text layer)
            if len(joined_text) < 30 and not table_bboxes and (f_page.get_images(full=True) or f_page.get_drawings()):
                pix = f_page.get_pixmap(dpi=200)
                img_bytes = pix.tobytes("png")
                ocr = _get_ocr_engine()
                result, _ = ocr(img_bytes)
                if result:
                    ocr_pages_count += 1
                    ocr_lines: list[str] = []
                    ocr_rects: list[list[float]] = []
                    iw = max(pix.width, 1)
                    ih = max(pix.height, 1)
                    for item in result:
                        quad, line_txt, _conf = item
                        clean_line = str(line_txt).strip()
                        if not clean_line:
                            continue
                        ocr_lines.append(clean_line)
                        xs = [pt[0] for pt in quad]
                        ys = [pt[1] for pt in quad]
                        ocr_rects.append(
                            [
                                round(min(xs) / iw, 4),
                                round(min(ys) / ih, 4),
                                round(max(xs) / iw, 4),
                                round(max(ys) / ih, 4),
                            ]
                        )
                    ocr_text = "\n".join(ocr_lines).strip()
                    if ocr_text:
                        for sub in _split_text_preserving_clauses(ocr_text, max_chars=900):
                            extracted.append(
                                ExtractedChunk(
                                    page_number=page_num,
                                    chunk_index=chunk_seq,
                                    chunk_type="ocr",
                                    clause_number=_extract_clause_number(sub),
                                    content=sub,
                                    highlight_rects=ocr_rects[:12],
                                )
                            )
                            chunk_seq += 1
                continue

            # 4. Split narrative text into clause-aware chunks
            for piece in _split_text_preserving_clauses(joined_text, max_chars=900):
                h_rects = _compute_text_highlight_rects(f_page, piece, block_norm_rects)
                extracted.append(
                    ExtractedChunk(
                        page_number=page_num,
                        chunk_index=chunk_seq,
                        chunk_type="text",
                        clause_number=_extract_clause_number(piece),
                        content=piece,
                        highlight_rects=h_rects,
                    )
                )
                chunk_seq += 1

        return extracted, page_count, ocr_pages_count
    finally:
        fitz_doc.close()
        plumber_doc.close()


def index_document_sync(document_id: int) -> None:
    """Runs background indexing for a document: queued -> processing -> ready / failed."""
    db = SessionLocal()
    try:
        doc = db.get(Document, document_id)
        if not doc:
            return
        doc.status = "processing"
        doc.error_reason = None
        db.commit()

        pdf_path = Path(doc.file_path)
        if not pdf_path.exists():
            raise FileNotFoundError(f"PDF file not found: {pdf_path}")

        extracted, page_count, ocr_pages = extract_pdf_chunks(pdf_path)
        if not extracted:
            raise ValueError("No readable text, table, or OCR content could be extracted from this PDF.")

        vectors = embed_texts([c.content for c in extracted])

        # Atomically replace chunks for this document
        db.execute(delete(Chunk).where(Chunk.document_id == doc.id))
        for item, vec in zip(extracted, vectors):
            db.add(
                Chunk(
                    document_id=doc.id,
                    page_number=item.page_number,
                    chunk_index=item.chunk_index,
                    chunk_type=item.chunk_type,
                    clause_number=item.clause_number,
                    content=item.content,
                    table_json=item.table_json,
                    highlight_rects=item.highlight_rects,
                    embedding=vec,
                )
            )

        doc.page_count = page_count
        doc.ocr_pages_count = ocr_pages
        doc.status = "ready"
        doc.error_reason = None
        db.commit()
        logger.info(
            "Indexed doc_id=%s (%s): %s pages (%s OCR), %s chunks",
            doc.id,
            doc.doc_key,
            page_count,
            ocr_pages,
            len(extracted),
        )
    except Exception as exc:
        logger.exception("Indexing failed for doc_id=%s", document_id)
        db.rollback()
        doc = db.get(Document, document_id)
        if doc:
            doc.status = "failed"
            doc.error_reason = str(exc)[:1000]
            db.commit()
    finally:
        db.close()


def enqueue_document_indexing(document_id: int) -> None:
    _INDEX_EXECUTOR.submit(index_document_sync, document_id)
