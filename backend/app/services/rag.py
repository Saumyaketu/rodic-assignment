import re
import time
from collections.abc import AsyncIterator
from datetime import date
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.models import Message, User
from app.services.llm import complete_text, stream_chat_completion
from app.services.retrieval import RetrievedPassage, RetrievalResult, retrieve_passages

HINDI_CHAR_RE = re.compile(r"[\u0900-\u097F]")

# Lightweight domain glossary so Hindi questions retrieve English engineering docs even without LLM rewrite
HINDI_GLOSSARY = {
    "मिट्टी": "subgrade soil",
    "सबग्रेड": "subgrade CBR",
    "डामर": "bitumen DBM BC",
    "बिटुमेन": "bitumen content",
    "तापमान": "temperature",
    "परीक्षण": "test frequency",
    "आवृत्ति": "test frequency",
    "कंक्रीट": "concrete grade curing",
    "क्लॉज": "clause",
    "धारा": "clause",
    "नियम": "rule circular",
    "परिवर्तन": "amendment circular",
    "सड़क": "road pavement",
    "पुल": "bridge",
    "पाइल": "pile depth",
    "रिटेंशन": "retention money",
    "क्लेम": "claim notice days",
}


def is_hindi_query(text_str: str) -> bool:
    return bool(HINDI_CHAR_RE.search(text_str))


async def build_search_query(question: str, history: list[Message]) -> tuple[str, bool]:
    """
    Expands follow-up questions (Core 7: e.g. 'and for DBM?') using recent conversation turns,
    and adds English search terms if the query is in Hindi (Stretch).
    """
    hindi = is_hindi_query(question)
    expanded = question.strip()

    # Expand short / contextual follow-up queries using recent user turns
    recent_user_msgs = [m.content for m in history if m.role == "user"][-2:]
    word_count = len(expanded.split())
    looks_like_followup = (
        word_count <= 7
        or bool(re.match(r"^(and|what about|how about|same for|for|also|and what)\b", expanded, re.IGNORECASE))
    )
    if recent_user_msgs and looks_like_followup:
        expanded = f"{recent_user_msgs[-1]} {expanded}"

    if hindi:
        glossary_hits = [eng for hi, eng in HINDI_GLOSSARY.items() if hi in expanded]
        llm_en = await complete_text(
            "Translate the user's Hindi road-engineering question into concise English search keywords only. Return only keywords.",
            expanded,
        )
        extra = llm_en or " ".join(glossary_hits)
        if extra:
            expanded = f"{expanded} {extra}".strip()

    return expanded, hindi


def _passage_to_citation_dict(index: int, p: RetrievedPassage) -> dict[str, Any]:
    return {
        "index": index,
        "chunk_id": p.chunk_id,
        "document_id": p.document_id,
        "doc_key": p.doc_key,
        "doc_title": p.doc_title,
        "page_number": p.page_number,
        "chunk_type": p.chunk_type,
        "clause_number": p.clause_number,
        "snippet": p.content[:360],
        "highlight_rects": p.highlight_rects,
        "score": round(p.rrf_score, 4),
    }


def _build_system_prompt(
    retrieval: RetrievalResult,
    as_on_date: date,
    reply_in_hindi: bool,
) -> str:
    lines = [
        "You are a strict, factual Road Project Document Assistant.",
        f"Current evaluation 'As On' Date: {as_on_date.isoformat()}.",
        "CRITICAL GROUNDING RULES:",
        "1. Answer ONLY using the provided Retrieved Passages below. Never use outside knowledge or invent facts.",
        "2. Cite every statement using the exact passage number like [1] or [2]. Do NOT invent document names or page numbers.",
        "3. If the Retrieved Passages do not contain enough information to answer, reply starting with 'NOT_FOUND_IN_DOCUMENTS:' and explain briefly what is missing.",
    ]
    if reply_in_hindi:
        lines.append("4. The user asked in Hindi. Write your explanation clearly in Hindi, while keeping citation markers [1], [2] intact.")

    if retrieval.exact_clause_requested:
        lines.append(
            f"VARIANT A (EXACT CLAUSE): The user asked about Clause {retrieval.exact_clause_requested}. "
            f"Quote Clause {retrieval.exact_clause_requested} word-for-word from the retrieved passage first, then mention any amending circular if one exists."
        )

    if retrieval.amendment_chains:
        lines.append("LATEST RULE WINS (AMENDMENTS ACTIVE AS OF THIS DATE):")
        for ch in retrieval.amendment_chains:
            lines.append(
                f"- Clause {ch['clause_number']} of {ch['original_doc_title']} was AMENDED by "
                f"'{ch['latest_circular_title']}' (effective {ch['latest_circular_effective_date']}). "
                "You MUST apply the latest amended rule, cite BOTH the original clause passage and the circular passage, "
                "and explicitly state what changed from the old rule to the new rule."
            )

    if retrieval.table_matches:
        lines.append("VARIANT B (TABLE PRECISION):")
        for tm in retrieval.table_matches:
            lines.append(
                f"- Matched table in '{tm['doc_title']}' (Page {tm['page_number']}), "
                f"headers={tm['headers']}, best matching rows={tm['matched_rows']}. "
                "Answer from the exact matching row and column, and include that table row in markdown table format."
            )

    if retrieval.conflict_info and retrieval.conflict_info.get("detected"):
        lines.append(
            "VARIANT D (CONFLICTING SAME-RANK DOCUMENTS): Two documents of equal rank disagree and neither amends the other. "
            "You MUST present BOTH documents with their titles, dates, and citations side-by-side, and MUST NOT choose one over the other."
        )

    lines.append("\n--- RETRIEVED PASSAGES ---")
    for idx, p in enumerate(retrieval.passages, start=1):
        meta = (
            f"[{idx}] Document: {p.doc_title} | Type: {p.doc_type} | Page: {p.page_number} | "
            f"Issued: {p.date_of_issue} | Effective: {p.effective_date} | Package: {p.package}"
        )
        if p.clause_number:
            meta += f" | Clause: {p.clause_number}"
        if p.amends_doc_key:
            meta += f" | Amends: {p.amends_doc_key} Clause {p.amends_clause}"
        lines.append(f"{meta}\n{p.content}\n")

    return "\n".join(lines)


def _extract_and_rewrite_citations(
    raw_answer: str,
    passages: list[RetrievedPassage],
) -> tuple[str, list[dict[str, Any]]]:
    """
    Core Requirement 3: Citations MUST come strictly from actually retrieved passages,
    never from unverified text written by the model.
    Maps [1], [2]... markers to canonical [Doc Title, p. X] citations and drops invalid numbers.
    """
    by_idx = {i: p for i, p in enumerate(passages, start=1)}
    used_indices: list[int] = []

    def _replace_marker(match: re.Match) -> str:
        nums = [int(n.strip()) for n in match.group(1).split(",") if n.strip().isdigit()]
        labels: list[str] = []
        for n in nums:
            if n in by_idx:
                if n not in used_indices:
                    used_indices.append(n)
                p = by_idx[n]
                labels.append(f"[{p.doc_title}, p. {p.page_number}]")
        return " ".join(labels)

    cleaned = re.sub(r"\[(\d+(?:\s*,\s*\d+)*)\]", _replace_marker, raw_answer)

    # Also match if model already wrote [Doc Title, p. X] matching a retrieved passage
    for idx, p in by_idx.items():
        canonical = f"[{p.doc_title}, p. {p.page_number}]"
        if canonical.lower() in cleaned.lower() and idx not in used_indices:
            used_indices.append(idx)

    # If model answered using passages without explicit [n], attach verified top supporting citations
    if not used_indices and passages:
        used_indices = [1] if len(passages) == 1 else [1, 2]
        suffix = " ".join(f"[{by_idx[i].doc_title}, p. {by_idx[i].page_number}]" for i in used_indices)
        cleaned = f"{cleaned.rstrip()}\n\nSources: {suffix}"

    verified_citations = [_passage_to_citation_dict(i, by_idx[i]) for i in used_indices]
    return cleaned, verified_citations


def _deterministic_grounded_summary(retrieval: RetrievalResult) -> str:
    """Fallback answer formatter when local Ollama/LLM endpoint is unreachable, strictly grounded in retrieved chunks."""
    parts: list[str] = []
    if retrieval.amendment_chains:
        ch = retrieval.amendment_chains[0]
        parts.append(
            f"**Latest Amended Rule (Clause {ch['clause_number']}):** Based on {ch['latest_circular_title']} "
            f"(effective {ch['latest_circular_effective_date']}), which amends {ch['original_doc_title']}:\n"
        )
    for idx, p in enumerate(retrieval.passages[:3], start=1):
        parts.append(f"- {p.content.strip()} [{idx}]")
    if retrieval.conflict_info and retrieval.conflict_info.get("detected"):
        parts.append(
            "\n**Note on Conflicting Documents:** Both equal-rank documents are shown above with their issue dates; neither supersedes the other."
        )
    parts.append(
        "\n*(Note: Live LLM endpoint was unreachable, so this grounded response was compiled directly from the retrieved passages.)*"
    )
    return "\n".join(parts)


async def run_rag_stream(
    db: Session,
    user: User,
    question: str,
    history: list[Message],
    as_on_date: Optional[date] = None,
) -> AsyncIterator[dict[str, Any]]:
    """
    Yields SSE event dicts:
      - {"type": "status", "data": ...}
      - {"type": "token", "data": "..."}
      - {"type": "done", "data": {...}}
    """
    t_start = time.perf_counter()
    effective_as_on = as_on_date or date.today()

    search_query, is_hindi = await build_search_query(question, history)
    t_ret0 = time.perf_counter()
    retrieval = retrieve_passages(db, user, search_query, as_on_date=effective_as_on, top_k=8)
    retrieval_ms = int((time.perf_counter() - t_ret0) * 1000)

    closest_dicts = [_passage_to_citation_dict(i, p) for i, p in enumerate(retrieval.closest_passages, start=1)]

    # Core Requirement 4: No guessing when no sufficient retrieved passages exist
    if not retrieval.is_sufficient:
        msg = (
            "मुझे आपके लिए उपलब्ध परियोजना दस्तावेज़ों में इसका उत्तर नहीं मिला।"
            if is_hindi
            else "I could not find an answer to this question in the project documents available to you."
        )
        yield {"type": "token", "data": msg}
        total_ms = int((time.perf_counter() - t_start) * 1000)
        yield {
            "type": "done",
            "data": {
                "content": msg,
                "citations": [],
                "closest_passages": closest_dicts,
                "conflict_info": None,
                "table_matches": [],
                "not_found": True,
                "as_on_date": str(effective_as_on),
                "retrieval_ms": retrieval_ms,
                "llm_ms": 0,
                "total_ms": total_ms,
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "estimated_cost_usd": 0.0,
                "model_used": "none (no-guessing guard)",
            },
        }
        return

    system_prompt = _build_system_prompt(retrieval, effective_as_on, is_hindi)
    chat_msgs = [{"role": m.role, "content": m.content} for m in history[-4:]]
    chat_msgs.append({"role": "user", "content": question})

    usage_out: dict[str, Any] = {}
    raw_chunks: list[str] = []
    llm_failed = False

    try:
        async for tok in stream_chat_completion(system_prompt, chat_msgs, usage_out):
            raw_chunks.append(tok)
            yield {"type": "token", "data": tok}
    except Exception:
        llm_failed = True

    if llm_failed or not "".join(raw_chunks).strip():
        fallback = _deterministic_grounded_summary(retrieval)
        raw_answer = fallback
        yield {"type": "token", "data": fallback}
    else:
        raw_answer = "".join(raw_chunks)

    # Check if model itself flagged NOT_FOUND_IN_DOCUMENTS
    if raw_answer.strip().startswith("NOT_FOUND_IN_DOCUMENTS:"):
        clean_msg = raw_answer.replace("NOT_FOUND_IN_DOCUMENTS:", "", 1).strip()
        total_ms = int((time.perf_counter() - t_start) * 1000)
        yield {
            "type": "done",
            "data": {
                "content": clean_msg,
                "citations": [],
                "closest_passages": closest_dicts,
                "conflict_info": None,
                "table_matches": [],
                "not_found": True,
                "as_on_date": str(effective_as_on),
                "retrieval_ms": retrieval_ms,
                "llm_ms": usage_out.get("llm_ms", 0),
                "total_ms": total_ms,
                "prompt_tokens": usage_out.get("prompt_tokens", 0),
                "completion_tokens": usage_out.get("completion_tokens", 0),
                "estimated_cost_usd": usage_out.get("estimated_cost_usd", 0.0),
                "model_used": usage_out.get("model_used", ""),
            },
        }
        return

    final_content, verified_citations = _extract_and_rewrite_citations(raw_answer, retrieval.passages)
    total_ms = int((time.perf_counter() - t_start) * 1000)

    yield {
        "type": "done",
        "data": {
            "content": final_content,
            "citations": verified_citations,
            "closest_passages": [],
            "conflict_info": retrieval.conflict_info,
            "table_matches": retrieval.table_matches,
            "not_found": False,
            "as_on_date": str(effective_as_on),
            "retrieval_ms": retrieval_ms,
            "llm_ms": usage_out.get("llm_ms", 0),
            "total_ms": total_ms,
            "prompt_tokens": usage_out.get("prompt_tokens", 0),
            "completion_tokens": usage_out.get("completion_tokens", 0),
            "estimated_cost_usd": usage_out.get("estimated_cost_usd", 0.0),
            "model_used": usage_out.get("model_used", "extractive-fallback"),
        },
    }
