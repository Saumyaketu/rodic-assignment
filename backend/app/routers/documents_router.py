import re
import uuid
from datetime import date
from pathlib import Path
from typing import Optional

import fitz
from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.auth import can_access_document, get_current_user, require_admin
from app.config import settings
from app.database import get_db
from app.models import Chunk, DOC_TYPE_AUTHORITY_RANK, Document, User
from app.schemas import DocumentOut
from app.services.ingestion import enqueue_document_indexing

router = APIRouter(prefix="/api/documents", tags=["documents"])


def _slugify(text_str: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text_str.lower()).strip("-")
    return slug[:80] or f"doc-{uuid.uuid4().hex[:8]}"


def _to_doc_out(doc: Document, chunk_count: int) -> DocumentOut:
    data = DocumentOut.model_validate(doc).model_dump()
    data["chunk_count"] = chunk_count
    return DocumentOut(**data)


@router.get("", response_model=list[DocumentOut])
def list_documents(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    docs = db.scalars(select(Document).where(Document.is_active.is_(True)).order_by(Document.id.asc())).all()
    counts = dict(
        db.execute(select(Chunk.document_id, func.count(Chunk.id)).group_by(Chunk.document_id)).all()
    )
    visible = [d for d in docs if can_access_document(current_user, d)]
    return [_to_doc_out(d, int(counts.get(d.id, 0))) for d in visible]


@router.post("", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
async def upload_document(
    title: str = Form(...),
    doc_type: str = Form(...),
    date_of_issue: date = Form(...),
    effective_date: date = Form(...),
    package: str = Form("all"),
    doc_key: Optional[str] = Form(None),
    amends_doc_key: Optional[str] = Form(None),
    amends_clause: Optional[str] = Form(None),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")

    resolved_key = _slugify(doc_key or title)
    if db.scalar(select(Document).where(Document.doc_key == resolved_key)):
        resolved_key = f"{resolved_key}-{uuid.uuid4().hex[:6]}"

    upload_dir = Path(settings.upload_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)
    safe_name = re.sub(r"[^a-zA-Z0-9._-]", "_", file.filename)
    dest_path = upload_dir / f"{resolved_key}_v1_{safe_name}"

    content = await file.read()
    dest_path.write_bytes(content)

    doc = Document(
        doc_key=resolved_key,
        title=title.strip(),
        filename=safe_name,
        file_path=str(dest_path),
        doc_type=doc_type,
        authority_rank=DOC_TYPE_AUTHORITY_RANK.get(doc_type, 30),
        date_of_issue=date_of_issue,
        effective_date=effective_date,
        package=package.strip() or "all",
        amends_doc_key=amends_doc_key.strip() if amends_doc_key else None,
        amends_clause=amends_clause.strip() if amends_clause else None,
        status="queued",
        version=1,
        is_active=True,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    enqueue_document_indexing(doc.id)
    return _to_doc_out(doc, 0)


@router.post("/{doc_id}/replace", response_model=DocumentOut)
async def replace_document(
    doc_id: int,
    file: UploadFile = File(...),
    title: Optional[str] = Form(None),
    date_of_issue: Optional[date] = Form(None),
    effective_date: Optional[date] = Form(None),
    package: Optional[str] = Form(None),
    amends_doc_key: Optional[str] = Form(None),
    amends_clause: Optional[str] = Form(None),
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    """
    Core Requirement 2: Replacing a document immediately purges all old chunks from the index
    and re-indexes the corrected version so no answer may ever come from the old version's text.
    """
    doc = db.get(Document, doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")

    new_version = doc.version + 1
    upload_dir = Path(settings.upload_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)
    safe_name = re.sub(r"[^a-zA-Z0-9._-]", "_", file.filename)
    dest_path = upload_dir / f"{doc.doc_key}_v{new_version}_{safe_name}"
    dest_path.write_bytes(await file.read())

    # Purge old chunks atomically so old text can never be retrieved
    db.execute(delete(Chunk).where(Chunk.document_id == doc.id))

    doc.filename = safe_name
    doc.file_path = str(dest_path)
    doc.version = new_version
    doc.status = "queued"
    doc.error_reason = None
    doc.page_count = 0
    doc.ocr_pages_count = 0
    if title:
        doc.title = title.strip()
    if date_of_issue:
        doc.date_of_issue = date_of_issue
    if effective_date:
        doc.effective_date = effective_date
    if package:
        doc.package = package.strip()
    if amends_doc_key is not None:
        doc.amends_doc_key = amends_doc_key.strip() or None
    if amends_clause is not None:
        doc.amends_clause = amends_clause.strip() or None

    db.commit()
    db.refresh(doc)
    enqueue_document_indexing(doc.id)
    return _to_doc_out(doc, 0)


@router.get("/{doc_id}/pdf")
def download_pdf(
    doc_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    doc = db.get(Document, doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    if not can_access_document(current_user, doc):
        raise HTTPException(status_code=403, detail="You do not have access to this package document.")
    pdf_path = Path(doc.file_path)
    if not pdf_path.exists():
        raise HTTPException(status_code=404, detail="PDF file missing on disk")
    return FileResponse(path=str(pdf_path), media_type="application/pdf", filename=doc.filename)


@router.get("/{doc_id}/pages/{page_number}/render")
def render_pdf_page(
    doc_id: int,
    page_number: int,
    chunk_id: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Renders a specific PDF page as PNG (with optional highlighted passage) for the citation viewer."""
    doc = db.get(Document, doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    if not can_access_document(current_user, doc):
        raise HTTPException(status_code=403, detail="You do not have access to this package document.")

    pdf_path = Path(doc.file_path)
    if not pdf_path.exists():
        raise HTTPException(status_code=404, detail="PDF file missing on disk")

    with fitz.open(pdf_path) as fdoc:
        if page_number < 1 or page_number > len(fdoc):
            raise HTTPException(status_code=400, detail=f"Invalid page number {page_number} (1..{len(fdoc)})")
        page = fdoc[page_number - 1]

        # Optionally burn-in yellow passage highlight if chunk_id is provided
        if chunk_id is not None:
            chunk = db.get(Chunk, chunk_id)
            if chunk and chunk.document_id == doc.id and chunk.page_number == page_number:
                pw, ph = page.rect.width, page.rect.height
                for r in chunk.highlight_rects or []:
                    if len(r) == 4:
                        rect = fitz.Rect(r[0] * pw, r[1] * ph, r[2] * pw, r[3] * ph)
                        annot = page.add_highlight_annot(rect)
                        annot.set_colors(stroke=(1.0, 0.92, 0.23))
                        annot.update()

        pix = page.get_pixmap(dpi=150)
        img_bytes = pix.tobytes("png")

    return Response(content=img_bytes, media_type="image/png")


@router.delete("/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    doc_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    doc = db.get(Document, doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    db.delete(doc)
    db.commit()
