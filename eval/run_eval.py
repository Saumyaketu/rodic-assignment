"""
Evaluation harness (Core Requirement 8):
Runs >= 25 questions against the live backend RAG pipeline and reports:
  1. Top-5 Retrieval Hit Rate (how often expected document & page are in top-5 retrieved passages)
  2. Citation Rate (how often the generated answer cites the expected document & page)
  3. Per-category breakdown & JSON export for PPT charts.

Usage inside backend container:
  python /app/eval/run_eval.py
"""
import asyncio
import json
import sys
from datetime import date
from pathlib import Path

# Allow running from repo root or /app
BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if BACKEND_DIR.exists():
    sys.path.insert(0, str(BACKEND_DIR))
else:
    sys.path.insert(0, "/app")

from sqlalchemy import select  # noqa: E402

from app.database import SessionLocal  # noqa: E402
from app.models import User  # noqa: E402
from app.services.rag import run_rag_stream  # noqa: E402
from app.services.retrieval import retrieve_passages  # noqa: E402


async def evaluate():
    questions_path = Path(__file__).resolve().parent / "questions.json"
    questions = json.loads(questions_path.read_text(encoding="utf-8"))

    db = SessionLocal()
    try:
        users = {u.username: u for u in db.scalars(select(User)).all()}
        if not users:
            raise RuntimeError("No users found in DB. Start the backend once to seed sample data.")

        top5_hits = 0
        citation_hits = 0
        results = []

        for q in questions:
            user = users.get(q["username"])
            if not user:
                raise RuntimeError(f"User {q['username']} missing in DB")
            as_on = date.fromisoformat(q["as_on_date"])

            # 1. Check Top-5 retrieval hit
            ret = retrieve_passages(db, user, q["question"], as_on_date=as_on, top_k=5)
            top5_pairs = [(p.doc_key, p.page_number) for p in ret.passages[:5]]
            target_pair = (q["expected_doc_key"], q["expected_page"])
            in_top5 = target_pair in top5_pairs
            if in_top5:
                top5_hits += 1

            # 2. Run full RAG stream and check verified citations
            done_payload = {}
            async for evt in run_rag_stream(db, user, q["question"], history=[], as_on_date=as_on):
                if evt["type"] == "done":
                    done_payload = evt["data"]

            cited_pairs = [
                (c["doc_key"], c["page_number"]) for c in (done_payload.get("citations") or [])
            ]
            cited_hit = target_pair in cited_pairs
            if cited_hit:
                citation_hits += 1

            cat = q.get("category", "general")
            results.append(
                {
                    "id": q["id"],
                    "category": cat,
                    "expected": f"{q['expected_doc_key']} p.{q['expected_page']}",
                    "in_top5": in_top5,
                    "cited": cited_hit,
                    "top5_returned": [f"{d} p.{p}" for d, p in top5_pairs],
                    "citations_returned": [f"{d} p.{p}" for d, p in cited_pairs],
                }
            )
            status_str = f"Top5={'PASS' if in_top5 else 'MISS'} | Cite={'PASS' if cited_hit else 'MISS'}"
            print(f"[{q['id']}] ({cat}) {status_str} -> expected {q['expected_doc_key']} p.{q['expected_page']}")

        total = len(questions)
        top5_pct = round(100.0 * top5_hits / total, 1)
        cite_pct = round(100.0 * citation_hits / total, 1)

        summary = {
            "total_questions": total,
            "top5_hits": top5_hits,
            "top5_hit_rate_pct": top5_pct,
            "citation_hits": citation_hits,
            "citation_rate_pct": cite_pct,
            "results": results,
        }
        out_path = Path(__file__).resolve().parent / "results.json"
        out_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")

        print("\n=== EVALUATION SUMMARY ===")
        print(f"Total Questions : {total}")
        print(f"Top-5 Hit Rate  : {top5_hits}/{total} ({top5_pct}%)")
        print(f"Citation Rate   : {citation_hits}/{total} ({cite_pct}%)")
        print(f"Detailed report saved to {out_path}")
    finally:
        db.close()


if __name__ == "__main__":
    asyncio.run(evaluate())
