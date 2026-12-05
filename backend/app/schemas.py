from datetime import date, datetime
from typing import Any, Optional
from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str
    password: str


class UserOut(BaseModel):
    id: int
    username: str
    full_name: str
    role: str
    packages: list[str]

    model_config = {"from_attributes": True}


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class DocumentOut(BaseModel):
    id: int
    doc_key: str
    title: str
    filename: str
    doc_type: str
    authority_rank: int
    date_of_issue: date
    effective_date: date
    package: str
    amends_doc_key: Optional[str] = None
    amends_clause: Optional[str] = None
    status: str
    error_reason: Optional[str] = None
    version: int
    is_active: bool
    page_count: int
    ocr_pages_count: int
    chunk_count: int = 0
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class CitationOut(BaseModel):
    index: int
    chunk_id: int
    document_id: int
    doc_key: str
    doc_title: str
    page_number: int
    chunk_type: str
    clause_number: Optional[str] = None
    snippet: str
    highlight_rects: list[list[float]] = Field(default_factory=list)
    score: float = 0.0


class ConversationCreate(BaseModel):
    title: Optional[str] = "New Project Query"
    as_on_date: Optional[date] = None


class AskRequest(BaseModel):
    question: str
    conversation_id: Optional[int] = None
    as_on_date: Optional[date] = None


class FeedbackCreate(BaseModel):
    message_id: int
    rating: str  # up | down
    comment: str = ""


class MessageOut(BaseModel):
    id: int
    conversation_id: int
    role: str
    content: str
    citations: list[dict[str, Any]] = Field(default_factory=list)
    closest_passages: list[dict[str, Any]] = Field(default_factory=list)
    conflict_info: Optional[dict[str, Any]] = None
    table_matches: list[dict[str, Any]] = Field(default_factory=list)
    not_found: bool = False
    as_on_date: Optional[date] = None
    retrieval_ms: int = 0
    llm_ms: int = 0
    total_ms: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    estimated_cost_usd: float = 0.0
    model_used: str = ""
    created_at: datetime

    model_config = {"from_attributes": True}


class ConversationOut(BaseModel):
    id: int
    title: str
    as_on_date: Optional[date] = None
    created_at: datetime
    updated_at: datetime
    messages: list[MessageOut] = Field(default_factory=list)

    model_config = {"from_attributes": True}
