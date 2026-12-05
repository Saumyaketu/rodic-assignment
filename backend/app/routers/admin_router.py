from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth import require_admin
from app.database import get_db
from app.models import Chunk, Document, Feedback, Message, User
from app.services.ingestion import enqueue_document_indexing

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/feedback")
def list_feedback(
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    rows = db.execute(
        select(Feedback, Message, User)
        .join(Message, Feedback.message_id == Message.id)
        .join(User, Feedback.user_id == User.id)
        .order_by(Feedback.created_at.desc())
    ).all()

    out = []
    for fb, msg, user in rows:
        # Find preceding user prompt in same conversation
        prev_user = db.scalar(
            select(Message)
            .where(
                Message.conversation_id == msg.conversation_id,
                Message.id < msg.id,
                Message.role == "user",
            )
            .order_by(Message.id.desc())
            .limit(1)
        )
        out.append(
            {
                "id": fb.id,
                "rating": fb.rating,
                "comment": fb.comment,
                "username": user.username,
                "user_role": user.role,
                "question": prev_user.content if prev_user else "",
                "answer_preview": msg.content[:300],
                "model_used": msg.model_used,
                "created_at": fb.created_at.isoformat(),
            }
        )
    return out


@router.get("/metrics")
def get_metrics(
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    """Stretch requirement: Time and cost per answer on an admin screen."""
    msgs = db.scalars(
        select(Message)
        .where(Message.role == "assistant")
        .order_by(Message.id.desc())
        .limit(100)
    ).all()

    total_answers = db.scalar(select(func.count(Message.id)).where(Message.role == "assistant")) or 0
    avg_total_ms = db.scalar(select(func.avg(Message.total_ms)).where(Message.role == "assistant")) or 0
    avg_ret_ms = db.scalar(select(func.avg(Message.retrieval_ms)).where(Message.role == "assistant")) or 0
    avg_llm_ms = db.scalar(select(func.avg(Message.llm_ms)).where(Message.role == "assistant")) or 0
    total_cost = db.scalar(select(func.sum(Message.estimated_cost_usd)).where(Message.role == "assistant")) or 0.0
    total_docs = db.scalar(select(func.count(Document.id)).where(Document.is_active.is_(True))) or 0
    total_chunks = db.scalar(select(func.count(Chunk.id))) or 0

    return {
        "summary": {
            "total_answers": int(total_answers),
            "avg_total_ms": round(float(avg_total_ms), 1),
            "avg_retrieval_ms": round(float(avg_ret_ms), 1),
            "avg_llm_ms": round(float(avg_llm_ms), 1),
            "total_cost_usd": round(float(total_cost), 6),
            "total_documents": int(total_docs),
            "total_chunks": int(total_chunks),
        },
        "recent_answers": [
            {
                "id": m.id,
                "model_used": m.model_used,
                "retrieval_ms": m.retrieval_ms,
                "llm_ms": m.llm_ms,
                "total_ms": m.total_ms,
                "prompt_tokens": m.prompt_tokens,
                "completion_tokens": m.completion_tokens,
                "estimated_cost_usd": m.estimated_cost_usd,
                "not_found": m.not_found,
                "created_at": m.created_at.isoformat(),
            }
            for m in msgs[:30]
        ],
    }


@router.post("/documents/{doc_id}/reindex")
def reindex_document(
    doc_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    doc = db.get(Document, doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    doc.status = "queued"
    doc.error_reason = None
    db.commit()
    enqueue_document_indexing(doc.id)
    return {"status": "queued", "doc_id": doc.id}
