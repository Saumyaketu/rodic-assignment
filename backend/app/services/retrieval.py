import logging
import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Optional

from sqlalchemy import func, or_, select, text
from sqlalchemy.orm import Session

from app.auth import is_unrestricted_user
from app.models import Chunk, Document, User
from app.services.embeddings import embed_query

logger = logging.getLogger(__name__)

CLAUSE_QUERY_RE = re.compile(r"(?<!Table\s)(?<!table\s)\b((?:[A-Z]{1,4}-)?\d+(?:\.\d+)+)\b")
EXACT_CLAUSE_HINT_RE = re.compile(r"\b(clause|sub-clause|section|cl\.?|word for word|verbatim)\b", re.IGNORECASE)
TABLE_HINT_RE = re.compile(r"\b(table\s+\d+(?:\.\d+)?|table|row|column|frequency|grade)\b", re.IGNORECASE)
STOPWORDS = {
    "what", "does", "the", "is", "are", "for", "and", "with", "from", "that", "this",
    "say", "about", "how", "many", "much", "when", "where", "which", "who", "whom",
    "in", "on", "at", "to", "of", "by", "or", "as", "an", "a", "be", "shall", "must",
    "can", "could", "would", "should", "will", "have", "has", "had", "per", "any",
    "between", "under", "into", "over", "than", "minimum", "maximum", "required",
    "requirement", "requirements", "document", "documents", "page", "rule", "latest",
}


@dataclass
class RetrievedPassage:
    chunk_id: int
    document_id: int
    doc_key: str
    doc_title: str
    doc_type: str
    authority_rank: int
    date_of_issue: date
    effective_date: date
    package: str
    amends_doc_key: Optional[str]
    amends_clause: Optional[str]
    page_number: int
    chunk_type: str
    clause_number: Optional[str]
    content: str
    table_json: Optional[dict]
    highlight_rects: list[list[float]]
    vector_sim: float = 0.0
    fts_rank: float = 0.0
    rrf_score: float = 0.0
    exact_clause_hit: bool = False
    is_amendment_link: bool = False


@dataclass
class RetrievalResult:
    passages: list[RetrievedPassage]
    closest_passages: list[RetrievedPassage]
    is_sufficient: bool
    exact_clause_requested: Optional[str] = None
    amendment_chains: list[dict[str, Any]] = field(default_factory=list)
    table_matches: list[dict[str, Any]] = field(default_factory=list)
    conflict_info: Optional[dict[str, Any]] = None


def _accessible_conditions(user: User, as_on_date: date) -> list:
    """
    CORE REQUIREMENT 6 (Access control at retrieval) + VARIANT C (As-on date):
    Applied directly inside PostgreSQL WHERE clause before any chunk reaches the app or LLM.
    """
    conds = [
        Document.is_active.is_(True),
        Document.status == "ready",
        Document.effective_date <= as_on_date,
    ]
    if not is_unrestricted_user(user):
        allowed_pkgs = list(user.packages or [])
        conds.append(or_(Document.package == "all", Document.package.in_(allowed_pkgs)))
    return conds


def _keywords(text_str: str) -> set[str]:
    tokens = re.findall(r"[a-z0-9]+(?:\.[0-9]+)?", text_str.lower())
    return {t for t in tokens if len(t) >= 2 and t not in STOPWORDS}


def _row_to_passage(chunk: Chunk, doc: Document, **extras) -> RetrievedPassage:
    return RetrievedPassage(
        chunk_id=chunk.id,
        document_id=doc.id,
        doc_key=doc.doc_key,
        doc_title=doc.title,
        doc_type=doc.doc_type,
        authority_rank=doc.authority_rank,
        date_of_issue=doc.date_of_issue,
        effective_date=doc.effective_date,
        package=doc.package,
        amends_doc_key=doc.amends_doc_key,
        amends_clause=doc.amends_clause,
        page_number=chunk.page_number,
        chunk_type=chunk.chunk_type,
        clause_number=chunk.clause_number,
        content=chunk.content,
        table_json=chunk.table_json,
        highlight_rects=chunk.highlight_rects or [],
        **extras,
    )


def _match_table_rows(query: str, passages: list[RetrievedPassage]) -> list[dict[str, Any]]:
    """Variant B: Finds exact matching row(s) in retrieved table chunks."""
    q_kw = _keywords(query)
    if not q_kw:
        return []
    matches: list[dict[str, Any]] = []
    for p in passages:
        if p.chunk_type != "table" or not p.table_json:
            continue
        headers = p.table_json.get("headers") or []
        rows = p.table_json.get("rows") or []
        scored_rows: list[tuple[int, list[str]]] = []
        for row in rows:
            row_text = " ".join(str(c) for c in row).lower()
            score = sum(1 for kw in q_kw if re.search(rf"\b{re.escape(kw)}\b", row_text))
            if score > 0:
                scored_rows.append((score, row))
        scored_rows.sort(key=lambda x: x[0], reverse=True)
        if scored_rows:
            best_score = scored_rows[0][0]
            top_rows = [r for sc, r in scored_rows if sc == best_score][:3]
            matches.append(
                {
                    "doc_title": p.doc_title,
                    "page_number": p.page_number,
                    "headers": headers,
                    "matched_rows": top_rows,
                }
            )
    return matches


def _detect_same_rank_conflict(query: str, passages: list[RetrievedPassage]) -> Optional[dict[str, Any]]:
    """
    Variant D: Detects when two documents of the same authority_rank disagree on a topic
    and neither amends the other.
    """
    if len(passages) < 2:
        return None
    q_kw = _keywords(query)
    candidates = passages[:6]
    for i in range(len(candidates)):
        for j in range(i + 1, len(candidates)):
            a, b = candidates[i], candidates[j]
            if a.document_id == b.document_id:
                continue
            if a.authority_rank != b.authority_rank:
                continue
            # Neither amends the other
            if a.amends_doc_key == b.doc_key or b.amends_doc_key == a.doc_key:
                continue
            # Check topic overlap with query + each other
            kw_a = _keywords(a.content)
            kw_b = _keywords(b.content)
            shared_topic = (kw_a & kw_b) - STOPWORDS
            query_overlap_a = len(q_kw & kw_a)
            query_overlap_b = len(q_kw & kw_b)
            if len(shared_topic) < 4 or query_overlap_a < 2 or query_overlap_b < 2:
                continue
            # Extract numeric quantities with optional units to detect disagreement
            nums_a = set(re.findall(r"\b\d+(?:\.\d+)?\s*(?:mm|cm|m|%|days|hours|kN|MPa|kg|km/h)?\b", a.content))
            nums_b = set(re.findall(r"\b\d+(?:\.\d+)?\s*(?:mm|cm|m|%|days|hours|kN|MPa|kg|km/h)?\b", b.content))
            nums_a = {n.strip() for n in nums_a if n.strip()}
            nums_b = {n.strip() for n in nums_b if n.strip()}
            if nums_a != nums_b and (nums_a - nums_b) and (nums_b - nums_a):
                return {
                    "detected": True,
                    "reason": f"Both '{a.doc_title}' and '{b.doc_title}' share authority rank ({a.authority_rank}) without amending each other, yet specify differing values.",
                    "positions": [
                        {
                            "document_id": a.document_id,
                            "doc_title": a.doc_title,
                            "doc_type": a.doc_type,
                            "date_of_issue": str(a.date_of_issue),
                            "effective_date": str(a.effective_date),
                            "page_number": a.page_number,
                            "snippet": a.content[:400],
                        },
                        {
                            "document_id": b.document_id,
                            "doc_title": b.doc_title,
                            "doc_type": b.doc_type,
                            "date_of_issue": str(b.date_of_issue),
                            "effective_date": str(b.effective_date),
                            "page_number": b.page_number,
                            "snippet": b.content[:400],
                        },
                    ],
                }
    return None


def retrieve_passages(
    db: Session,
    user: User,
    query: str,
    as_on_date: Optional[date] = None,
    top_k: int = 8,
) -> RetrievalResult:
    effective_as_on = as_on_date or date.today()
    base_conds = _accessible_conditions(user, effective_as_on)
    clause_mentions = CLAUSE_QUERY_RE.findall(query)
    exact_clause_requested = clause_mentions[0] if (clause_mentions and EXACT_CLAUSE_HINT_RE.search(query)) else (
        clause_mentions[0] if len(clause_mentions) == 1 else None
    )

    pool: dict[int, RetrievedPassage] = {}

    def upsert_passage(chunk: Chunk, doc: Document, **updates):
        if chunk.id not in pool:
            pool[chunk.id] = _row_to_passage(chunk, doc)
        p = pool[chunk.id]
        for k, v in updates.items():
            if k == "rrf_score":
                p.rrf_score += v
            else:
                setattr(p, k, v)

    # 1. Variant A: Exact clause lookup (bypasses low vector rank)
    if clause_mentions:
        for cl in clause_mentions:
            stmt_clause = (
                select(Chunk, Document)
                .join(Document, Chunk.document_id == Document.id)
                .where(
                    *base_conds,
                    or_(
                        func.lower(Chunk.clause_number) == cl.lower(),
                        Chunk.content.op("~*")(rf"\mClause\s+{re.escape(cl)}\M"),
                        Chunk.content.op("~*")(rf"\m{re.escape(cl)}\M"),
                    ),
                )
                .limit(10)
            )
            for chunk, doc in db.execute(stmt_clause).all():
                is_primary = (chunk.clause_number or "").lower() == cl.lower()
                upsert_passage(
                    chunk,
                    doc,
                    exact_clause_hit=True,
                    rrf_score=2.5 if is_primary else 1.2,
                )

    # 2. Vector similarity search (pgvector cosine distance)
    query_vec = embed_query(query)
    dist_expr = Chunk.embedding.cosine_distance(query_vec)
    stmt_vec = (
        select(Chunk, Document, dist_expr.label("dist"))
        .join(Document, Chunk.document_id == Document.id)
        .where(*base_conds, Chunk.embedding.is_not(None))
        .order_by(dist_expr.asc())
        .limit(20)
    )
    for rank_idx, (chunk, doc, dist) in enumerate(db.execute(stmt_vec).all()):
        sim = max(0.0, 1.0 - float(dist or 1.0))
        upsert_passage(
            chunk,
            doc,
            vector_sim=sim,
            rrf_score=1.0 / (40 + rank_idx + 1),
        )

    # 3. Full-text search (PostgreSQL tsvector)
    q_kw = _keywords(query)
    if q_kw:
        ts_query = func.websearch_to_tsquery("english", query)
        ts_rank = func.ts_rank_cd(Chunk.search_vector, ts_query)
        stmt_fts = (
            select(Chunk, Document, ts_rank.label("rank"))
            .join(Document, Chunk.document_id == Document.id)
            .where(*base_conds, Chunk.search_vector.op("@@")(ts_query))
            .order_by(ts_rank.desc())
            .limit(20)
        )
        fts_rows = db.execute(stmt_fts).all()
        # Fallback OR-joined tsquery if websearch AND query was too strict
        if not fts_rows:
            or_query_str = " OR ".join(sorted(q_kw)[:10])
            ts_or = func.websearch_to_tsquery("english", or_query_str)
            ts_or_rank = func.ts_rank_cd(Chunk.search_vector, ts_or)
            stmt_fts_or = (
                select(Chunk, Document, ts_or_rank.label("rank"))
                .join(Document, Chunk.document_id == Document.id)
                .where(*base_conds, Chunk.search_vector.op("@@")(ts_or))
                .order_by(ts_or_rank.desc())
                .limit(20)
            )
            fts_rows = db.execute(stmt_fts_or).all()

        for rank_idx, (chunk, doc, rnk) in enumerate(fts_rows):
            upsert_passage(
                chunk,
                doc,
                fts_rank=float(rnk or 0.0),
                rrf_score=1.15 / (40 + rank_idx + 1),
            )

    # Keyword-overlap bonus for exact domain tokens & table headers/rows
    is_table_query = bool(TABLE_HINT_RE.search(query))
    for p in pool.values():
        p_kw = _keywords(p.content)
        overlap = len(q_kw & p_kw)
        if q_kw:
            p.rrf_score += 0.06 * (overlap / max(len(q_kw), 1))
        if p.chunk_type == "table":
            if overlap >= 2 or is_table_query:
                p.rrf_score += 0.08 if is_table_query else 0.04
        # Exact phrase bonus for table titles or key identifiers (e.g. "Table 3.1", "M35", "DLP")
        if is_table_query and p.chunk_type == "table" and any(tok in p.content.lower() for tok in q_kw):
            p.rrf_score += 0.04

    ranked = sorted(pool.values(), key=lambda x: x.rrf_score, reverse=True)

    # 4. Core Requirement 5: Latest rule wins — resolve amendment chains bidirectionally
    amendment_chains: list[dict[str, Any]] = []
    seen_chains: set[tuple[str, str]] = set()
    targets_to_resolve: list[tuple[str, str, float]] = []

    for p in ranked[:3]:
        if p.clause_number and p.doc_type != "circular":
            targets_to_resolve.append((p.doc_key, p.clause_number, p.rrf_score))
        if p.doc_type == "circular" and p.amends_doc_key and p.amends_clause:
            targets_to_resolve.append((p.amends_doc_key, p.amends_clause, p.rrf_score))

    # Also check if query explicitly named a clause that belongs to an accessible document
    for cl in clause_mentions:
        for p in ranked:
            if (p.clause_number or "").lower() == cl.lower() and p.doc_type != "circular":
                targets_to_resolve.append((p.doc_key, p.clause_number or cl, p.rrf_score))

    for target_doc_key, target_clause, anchor_score in targets_to_resolve:
        key = (target_doc_key.lower(), target_clause.lower())
        if key in seen_chains:
            continue
        seen_chains.add(key)

        # Fetch all active circulars amending (target_doc_key, target_clause) as of as_on_date
        stmt_circ = (
            select(Chunk, Document)
            .join(Document, Chunk.document_id == Document.id)
            .where(
                *base_conds,
                Document.doc_type == "circular",
                func.lower(Document.amends_doc_key) == target_doc_key.lower(),
                func.lower(Document.amends_clause) == target_clause.lower(),
            )
            .order_by(Document.effective_date.asc(), Document.date_of_issue.asc(), Chunk.chunk_index.asc())
        )
        circ_rows = db.execute(stmt_circ).all()
        if not circ_rows:
            continue

        # Also fetch original base clause chunk(s) if not already in pool
        stmt_orig = (
            select(Chunk, Document)
            .join(Document, Chunk.document_id == Document.id)
            .where(
                *base_conds,
                func.lower(Document.doc_key) == target_doc_key.lower(),
                or_(
                    func.lower(Chunk.clause_number) == target_clause.lower(),
                    Chunk.content.op("~*")(rf"\m{re.escape(target_clause)}\M"),
                ),
            )
            .order_by(Chunk.chunk_index.asc())
            .limit(3)
        )
        orig_rows = db.execute(stmt_orig).all()

        orig_passages: list[RetrievedPassage] = []
        for chunk, doc in orig_rows:
            upsert_passage(chunk, doc, is_amendment_link=True)
            pool[chunk.id].rrf_score = max(pool[chunk.id].rrf_score, anchor_score + 0.02)
            orig_passages.append(pool[chunk.id])

        circ_passages: list[RetrievedPassage] = []
        for chunk, doc in circ_rows:
            upsert_passage(chunk, doc, is_amendment_link=True)
            pool[chunk.id].rrf_score = max(pool[chunk.id].rrf_score, anchor_score + 0.05)
            circ_passages.append(pool[chunk.id])

        latest_circ = circ_passages[-1]
        amendment_chains.append(
            {
                "base_doc_key": target_doc_key,
                "clause_number": target_clause,
                "original_doc_title": orig_passages[0].doc_title if orig_passages else target_doc_key,
                "original_page": orig_passages[0].page_number if orig_passages else None,
                "original_snippet": orig_passages[0].content if orig_passages else "",
                "latest_circular_title": latest_circ.doc_title,
                "latest_circular_effective_date": str(latest_circ.effective_date),
                "latest_circular_page": latest_circ.page_number,
                "latest_circular_snippet": latest_circ.content,
            }
        )

    final_ranked = sorted(pool.values(), key=lambda x: x.rrf_score, reverse=True)[:top_k]

    # 5. Core Requirement 4: Sufficiency check ("No guessing")
    is_sufficient = False
    if final_ranked:
        top = final_ranked[0]
        top_overlap = len(q_kw & _keywords(top.content))
        max_sim = max(p.vector_sim for p in final_ranked)
        max_fts = max(p.fts_rank for p in final_ranked)
        max_overlap = max(len(q_kw & _keywords(p.content)) for p in final_ranked)
        if top.exact_clause_hit or amendment_chains:
            is_sufficient = True
        elif max_sim >= 0.48 and (max_overlap >= 1 or max_fts > 0.01):
            is_sufficient = True
        elif max_fts >= 0.05 and max_overlap >= 2:
            is_sufficient = True
        elif max_overlap >= 3:
            is_sufficient = True

    table_matches = _match_table_rows(query, final_ranked) if is_sufficient else []
    conflict_info = _detect_same_rank_conflict(query, final_ranked) if is_sufficient else None

    return RetrievalResult(
        passages=final_ranked if is_sufficient else [],
        closest_passages=final_ranked[:3],
        is_sufficient=is_sufficient,
        exact_clause_requested=exact_clause_requested,
        amendment_chains=amendment_chains,
        table_matches=table_matches,
        conflict_info=conflict_info,
    )
