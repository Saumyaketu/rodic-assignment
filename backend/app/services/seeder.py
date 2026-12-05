import json
import logging
import shutil
import sys
from datetime import date
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import hash_password
from app.config import settings
from app.database import SessionLocal
from app.models import DOC_TYPE_AUTHORITY_RANK, Document, User
from app.services.ingestion import enqueue_document_indexing

logger = logging.getLogger(__name__)

DEMO_USERS = [
    {
        "username": "admin",
        "full_name": "Project Admin",
        "password": "password123",
        "role": "admin",
        "packages": ["all"],
    },
    {
        "username": "eng_pkg1",
        "full_name": "Site Engineer (PKG-1)",
        "password": "password123",
        "role": "engineer",
        "packages": ["PKG-1"],
    },
    {
        "username": "eng_pkg2",
        "full_name": "Site Engineer (PKG-2)",
        "password": "password123",
        "role": "engineer",
        "packages": ["PKG-2"],
    },
    {
        "username": "headoffice",
        "full_name": "Head Office Chief Engineer",
        "password": "password123",
        "role": "head_office",
        "packages": ["all"],
    },
]


def seed_users(db: Session) -> None:
    for u in DEMO_USERS:
        exists = db.scalar(select(User).where(User.username == u["username"]))
        if not exists:
            db.add(
                User(
                    username=u["username"],
                    full_name=u["full_name"],
                    password_hash=hash_password(u["password"]),
                    role=u["role"],
                    packages=u["packages"],
                )
            )
    db.commit()


def ensure_sample_pdfs_generated(sample_dir: Path) -> None:
    manifest_path = sample_dir / "manifest.json"
    pdfs_dir = sample_dir / "pdfs"
    if manifest_path.exists() and pdfs_dir.exists() and len(list(pdfs_dir.glob("*.pdf"))) >= 25:
        return
    gen_script = sample_dir / "generate_sample_pdfs.py"
    if gen_script.exists():
        logger.info("Generating 25 sample road-project PDFs in %s ...", sample_dir)
        sys.path.insert(0, str(sample_dir))
        import generate_sample_pdfs

        generate_sample_pdfs.build_dataset()


def seed_sample_documents(db: Session) -> None:
    sample_dir = Path(settings.sample_data_dir)
    ensure_sample_pdfs_generated(sample_dir)

    manifest_path = sample_dir / "manifest.json"
    if not manifest_path.exists():
        logger.warning("Sample manifest not found at %s", manifest_path)
        return

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    upload_dir = Path(settings.upload_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)

    queued_ids: list[int] = []
    for entry in manifest:
        existing = db.scalar(select(Document).where(Document.doc_key == entry["doc_key"]))
        if existing:
            if existing.status in ("queued", "processing"):
                queued_ids.append(existing.id)
            continue

        src_pdf = sample_dir / "pdfs" / entry["filename"]
        if not src_pdf.exists():
            continue

        dest_pdf = upload_dir / f"{entry['doc_key']}_v1_{entry['filename']}"
        shutil.copy2(src_pdf, dest_pdf)

        doc_type = entry["doc_type"]
        doc = Document(
            doc_key=entry["doc_key"],
            title=entry["title"],
            filename=entry["filename"],
            file_path=str(dest_pdf),
            doc_type=doc_type,
            authority_rank=DOC_TYPE_AUTHORITY_RANK.get(doc_type, 30),
            date_of_issue=date.fromisoformat(entry["date_of_issue"]),
            effective_date=date.fromisoformat(entry["effective_date"]),
            package=entry.get("package", "all"),
            amends_doc_key=entry.get("amends_doc_key"),
            amends_clause=entry.get("amends_clause"),
            status="queued",
            version=1,
            is_active=True,
        )
        db.add(doc)
        db.flush()
        queued_ids.append(doc.id)

    db.commit()
    for doc_id in queued_ids:
        enqueue_document_indexing(doc_id)
    if queued_ids:
        logger.info("Queued %d sample PDFs for background indexing.", len(queued_ids))


def run_startup_seed() -> None:
    db = SessionLocal()
    try:
        seed_users(db)
        if settings.auto_seed_sample_data:
            seed_sample_documents(db)
    finally:
        db.close()


seed_users_and_sample_docs = run_startup_seed
