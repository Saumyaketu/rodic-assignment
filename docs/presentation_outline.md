# Presentation Outline (11 Slides) — Assignment 3: Project Document Assistant (RAG)

## Slide 1: Title & Problem Statement
- **Project**: NH-44 Project Document Assistant (Cited RAG Chatbot)
- **Pain Point**: Road projects span hundreds of pages (Contracts, Tech Specs, Quality Tables, Circulars, Package Minutes, Scanned Notes). Engineers frequently apply superseded clauses or leak/mix package rules.
- **Goal**: Grounded answers with clickable page-level highlights, latest amended rule enforcement, and strict retrieval-level access control.

## Slide 2: Core Requirements & Hard Challenges Solved
- **Cited Answers Only**: Every citation comes strictly from retrieved database chunks (`[Doc, p. X]`), opening the exact PDF page with yellow highlight boxes.
- **Latest Rule Wins**: Bidirectional amendment resolution chains original clauses with active circulars as of the selected date.
- **Zero Package Leakage**: Access control runs inside PostgreSQL `WHERE` before chunks enter application memory or reach the LLM.
- **No Guessing**: Confidence/overlap guard returns "Could not find" + closest accessible passages.

## Slide 3: System Architecture
- **Frontend**: React + TypeScript + Vite + Tailwind (SSE streaming chat, As-On Date picker, split-pane PDF page highlighter).
- **Backend**: FastAPI + SQLAlchemy + Async Background Indexer.
- **Storage**: PostgreSQL 16 + `pgvector` (384-dim `BAAI/bge-small-en-v1.5`) + `TSVECTOR` GIN index.
- **PDF/OCR**: `PyMuPDF` + `pdfplumber` (whole-table chunks) + `RapidOCR` (image-only pages).
- **LLM**: Local `Ollama (llama3.2:3b)` default with `.env` plug-in support for Gemini / OpenAI.

## Slide 4: Data Model & Ingestion Pipeline
- Schema diagram: `users`, `documents`, `chunks` (with `table_json`, `highlight_rects`, `embedding`, `search_vector`), `conversations`, `messages`, `feedback`.
- Background lifecycle: `queued -> processing -> ready / failed (with reason)`.
- Atomic document replacement: purges old chunks in a DB transaction prior to re-indexing v2.

## Slide 5: Hybrid Retrieval & Amendment Resolution
- **Hybrid RRF**: Combines `pgvector` cosine similarity + `tsvector` BM25/FTS + exact clause lookup (`Variant A`).
- **Amendment Chain**: Matches `(doc_key, clause_number)` <-> `(amends_doc_key, amends_clause)`, sorting circulars chronologically and highlighting what changed.

## Slide 6: Security — Retrieval-Level Access Control
- Shows exact SQL `WHERE` filter: `is_active = TRUE AND status = 'ready' AND effective_date <= as_on_date AND (unrestricted OR package = 'all' OR package IN user.packages)`.
- Enforced identically across vector search, FTS, clause lookup, amendment resolution, closest-passages fallback, and PDF render endpoints (`403 Forbidden`).

## Slide 7: All Four Variants Implemented (A, B, C, D)
- **Variant A**: Clause `13.3` verbatim lookup even when semantic similarity is low.
- **Variant B**: Whole-table chunking (`Table 2.1`, `Table 3.1`) + exact row/column card rendering.
- **Variant C**: "As On Date" picker (`2025-06-01` shows 30% AIV / 5% retention; `2026-07-01` applies Circular 01 24% / Circular 06 3%).
- **Variant D**: Equal-rank conflict detection (`Memo A` 40 mm vs `Memo B` 50 mm shown side-by-side).

## Slide 8: Stretch Features & UX
- Interactive split-pane PDF Citation Viewer with normalized bounding-box yellow highlights (works on both native text and OCR scanned pages!).
- Multi-turn follow-up resolution (`"and for DBM?"`).
- Hindi query understanding & responses.
- Admin Dashboard: Thumbs up/down feedback log + per-answer latency & token cost metrics.

## Slide 9: Evaluation Results (28-Question Benchmark)
- Dataset: 28 questions across Contracts, Tech Specs, Tables, 6 Circulars, Package Minutes, OCR Scans, and As-On Date checks.
- Report metrics from `eval/run_eval.py`:
  - **Top-5 Retrieval Hit Rate**: `28 / 28 (100.0%)` (from `eval/results.json`)
  - **Answer Citation Rate**: `27 / 28 (96.4%)` (from `eval/results.json`)
- Automated Pytest coverage: chunking/OCR, SQL access filter, amendment chain, replacement purge, Variants A–D, citation grounding.

## Slide 10: Live Demo Walkthrough
1. Login as `eng_pkg1` -> ask about WMM Clause `4.12.3` -> click citation to view highlighted PDF.
2. Switch "As On" date to `2025-06-01` -> see pre-circular 30% rule.
3. Ask about `PKG-2` Toll Plaza -> blocked with "Could not find" (zero leakage).
4. Switch to `admin` -> replace `Temporary Diversion Spec` -> verify old 5.5m text is gone.

## Slide 11: Assumptions, Tradeoffs & Next Steps
- Tradeoffs: `fastembed` CPU ONNX chosen for zero-key reliable Docker startup; `PyMuPDF` page rendering chosen so OCR scanned pages support identical highlight overlays.
- Future enhancements: Cross-encoder reranker, multi-document diff viewer for circulars, OAuth/SSO integration.
