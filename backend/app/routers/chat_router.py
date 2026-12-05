import json
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.database import SessionLocal, get_db
from app.models import Conversation, Feedback, Message, User
from app.schemas import AskRequest, ConversationCreate, ConversationOut, FeedbackCreate, MessageOut
from app.services.rag import run_rag_stream

router = APIRouter(prefix="/api/chat", tags=["chat"])


@router.get("/conversations", response_model=list[ConversationOut])
def list_conversations(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    convs = db.scalars(
        select(Conversation)
        .where(Conversation.user_id == current_user.id)
        .order_by(Conversation.updated_at.desc(), Conversation.id.desc())
    ).all()
    return [
        ConversationOut(
            id=c.id,
            title=c.title,
            as_on_date=c.as_on_date,
            created_at=c.created_at,
            updated_at=c.updated_at,
            messages=[],
        )
        for c in convs
    ]


@router.post("/conversations", response_model=ConversationOut, status_code=status.HTTP_201_CREATED)
def create_conversation(
    payload: ConversationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    conv = Conversation(
        user_id=current_user.id,
        title=(payload.title or "New Project Query")[:200],
        as_on_date=payload.as_on_date,
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return ConversationOut.model_validate(conv)


@router.get("/conversations/{conv_id}", response_model=ConversationOut)
def get_conversation(
    conv_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    conv = db.get(Conversation, conv_id)
    if not conv or (conv.user_id != current_user.id and current_user.role != "admin"):
        raise HTTPException(status_code=404, detail="Conversation not found")
    msgs = db.scalars(
        select(Message).where(Message.conversation_id == conv.id).order_by(Message.id.asc())
    ).all()
    return ConversationOut(
        id=conv.id,
        title=conv.title,
        as_on_date=conv.as_on_date,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
        messages=[MessageOut.model_validate(m) for m in msgs],
    )


@router.delete("/conversations/{conv_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_conversation(
    conv_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    conv = db.get(Conversation, conv_id)
    if not conv or conv.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Conversation not found")
    db.delete(conv)
    db.commit()


@router.post("/ask")
async def ask_question(
    payload: AskRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    question = payload.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="Question cannot be empty.")

    if payload.conversation_id:
        conv = db.get(Conversation, payload.conversation_id)
        if not conv or conv.user_id != current_user.id:
            raise HTTPException(status_code=404, detail="Conversation not found")
    else:
        conv = Conversation(
            user_id=current_user.id,
            title=question[:70],
            as_on_date=payload.as_on_date,
        )
        db.add(conv)
        db.commit()
        db.refresh(conv)

    history = db.scalars(
        select(Message).where(Message.conversation_id == conv.id).order_by(Message.id.asc())
    ).all()

    user_msg = Message(
        conversation_id=conv.id,
        role="user",
        content=question,
        as_on_date=payload.as_on_date,
    )
    db.add(user_msg)
    if payload.as_on_date is not None:
        conv.as_on_date = payload.as_on_date
    db.commit()

    conv_id = conv.id
    user_id = current_user.id
    effective_as_on: Optional[date] = payload.as_on_date

    async def event_stream():
        stream_db = SessionLocal()
        try:
            u = stream_db.get(User, user_id)
            yield f"event: meta\ndata: {json.dumps({'conversation_id': conv_id})}\n\n"
            async for evt in run_rag_stream(stream_db, u, question, history, as_on_date=effective_as_on):
                if evt["type"] == "token":
                    yield f"event: token\ndata: {json.dumps({'token': evt['data']})}\n\n"
                elif evt["type"] == "done":
                    d = evt["data"]
                    assistant_msg = Message(
                        conversation_id=conv_id,
                        role="assistant",
                        content=d["content"],
                        citations=d["citations"],
                        closest_passages=d["closest_passages"],
                        conflict_info=d["conflict_info"],
                        table_matches=d["table_matches"],
                        not_found=d["not_found"],
                        as_on_date=effective_as_on or date.today(),
                        retrieval_ms=d["retrieval_ms"],
                        llm_ms=d["llm_ms"],
                        total_ms=d["total_ms"],
                        prompt_tokens=d["prompt_tokens"],
                        completion_tokens=d["completion_tokens"],
                        estimated_cost_usd=d["estimated_cost_usd"],
                        model_used=d["model_used"],
                    )
                    stream_db.add(assistant_msg)
                    stream_db.commit()
                    stream_db.refresh(assistant_msg)
                    d["message_id"] = assistant_msg.id
                    d["conversation_id"] = conv_id
                    yield f"event: done\ndata: {json.dumps(d)}\n\n"
        finally:
            stream_db.close()

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.post("/feedback")
def submit_feedback(
    payload: FeedbackCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if payload.rating not in ("up", "down"):
        raise HTTPException(status_code=400, detail="Rating must be 'up' or 'down'")
    msg = db.get(Message, payload.message_id)
    if not msg or msg.role != "assistant":
        raise HTTPException(status_code=404, detail="Assistant message not found")

    existing = db.scalar(
        select(Feedback).where(Feedback.message_id == msg.id, Feedback.user_id == current_user.id)
    )
    if existing:
        existing.rating = payload.rating
        existing.comment = payload.comment.strip()
    else:
        db.add(
            Feedback(
                message_id=msg.id,
                user_id=current_user.id,
                rating=payload.rating,
                comment=payload.comment.strip(),
            )
        )
    db.commit()
    return {"status": "ok"}
