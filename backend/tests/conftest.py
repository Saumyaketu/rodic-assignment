import os
from datetime import date
from pathlib import Path

import fitz
import pytest
from PIL import Image, ImageDraw
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

# Use deterministic fast test embeddings during unit tests unless overridden
os.environ.setdefault("EMBEDDING_PROVIDER", "test")

from app.auth import hash_password  # noqa: E402
from app.config import settings  # noqa: E402
from app.database import Base  # noqa: E402
from app.models import Chunk, DOC_TYPE_AUTHORITY_RANK, Document, User  # noqa: E402
from app.services.ingestion import index_document_sync  # noqa: E402


@pytest.fixture(scope="session")
def test_engine():
    url = os.environ.get("TEST_DATABASE_URL", settings.database_url)
    eng = create_engine(url, future=True)
    with eng.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.create_all(bind=eng)
    with eng.begin() as conn:
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_chunks_search_vector ON chunks USING GIN (search_vector)"))
    return eng


@pytest.fixture()
def db_session(test_engine, monkeypatch, tmp_path):
    TestingSessionLocal = sessionmaker(bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    monkeypatch.setattr("app.services.ingestion.SessionLocal", TestingSessionLocal)
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path / "uploads"))

    db = TestingSessionLocal()
    # Clean tables in reverse dependency order for an isolated test run
    for tbl in reversed(Base.metadata.sorted_tables):
        db.execute(tbl.delete())
    db.commit()

    try:
        yield db
    finally:
        db.close()


def make_text_pdf(path: Path, pages_lines: list[list[str]]) -> Path:
    doc = fitz.open()
    for lines in pages_lines:
        page = doc.new_page(width=595, height=842)
        y = 60
        for ln in lines:
            page.insert_textbox(fitz.Rect(48, y, 545, y + 90), ln, fontsize=10.5, fontname="helv")
            y += 68
    doc.save(path)
    doc.close()
    return path


def make_table_pdf(path: Path, headers: list[str], rows: list[list[str]]) -> Path:
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((48, 50), "Quality Control Testing Schedule", fontsize=12, fontname="hebo")
    x0, y0 = 48, 80
    col_w = 115
    row_h = 26
    for r_idx, row in enumerate([headers, *rows]):
        for c_idx, cell in enumerate(row):
            rect = fitz.Rect(x0 + c_idx * col_w, y0 + r_idx * row_h, x0 + (c_idx + 1) * col_w, y0 + (r_idx + 1) * row_h)
            page.draw_rect(rect, color=(0.2, 0.2, 0.2), width=0.8)
            page.insert_textbox(fitz.Rect(rect.x0 + 4, rect.y0 + 5, rect.x1 - 4, rect.y1 - 3), cell, fontsize=8.5)
    doc.save(path)
    doc.close()
    return path


def make_scanned_pdf(path: Path, lines: list[str]) -> Path:
    img = Image.new("RGB", (1100, 1500), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    y = 100
    for ln in lines:
        draw.text((80, y), ln, fill=(0, 0, 0))
        y += 50
    tmp_png = path.with_suffix(".png")
    img.save(tmp_png)
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    page.insert_image(fitz.Rect(0, 0, 595, 842), filename=str(tmp_png))
    doc.save(path)
    doc.close()
    tmp_png.unlink(missing_ok=True)
    return path


def create_user(db, username: str, role: str, packages: list[str]) -> User:
    u = User(
        username=username,
        full_name=username,
        password_hash=hash_password("pass"),
        role=role,
        packages=packages,
    )
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


def create_and_index_doc(
    db,
    doc_key: str,
    title: str,
    pdf_path: Path,
    doc_type: str = "technical_spec",
    package: str = "all",
    effective: date = date(2025, 1, 15),
    issue: date = date(2025, 1, 10),
    amends_doc_key: str | None = None,
    amends_clause: str | None = None,
) -> Document:
    doc = Document(
        doc_key=doc_key,
        title=title,
        filename=pdf_path.name,
        file_path=str(pdf_path),
        doc_type=doc_type,
        authority_rank=DOC_TYPE_AUTHORITY_RANK.get(doc_type, 30),
        date_of_issue=issue,
        effective_date=effective,
        package=package,
        amends_doc_key=amends_doc_key,
        amends_clause=amends_clause,
        status="queued",
        version=1,
        is_active=True,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    index_document_sync(doc.id)
    db.refresh(doc)
    return doc
