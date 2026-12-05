# NH-44 Project Document Assistant (RAG) — Assignment 3

A grounded Retrieval-Augmented Generation (RAG) chatbot for road infrastructure projects. Answers engineers' questions strictly from project PDFs with **page-level highlighted citations**, enforces **latest amended rules** via circulars, guarantees **zero leakage of package-restricted documents** at the SQL retrieval layer, and implements **all four Variants (A, B, C, D)**.

---

## 1. Quick Start (One-Command Run)

### Prerequisites
- **Docker & Docker Compose**
- **LLM Setup** (choose one):
  - **Option A — Local Ollama (Default)**: Install [Ollama](https://ollama.com) on your host and pull the default model:
    ```bash
    ollama pull llama3.2:3b
    ```
    *(Or run Ollama inside Docker via `docker compose --profile with-ollama up --build` and `docker exec -it rodic_rag_ollama ollama pull llama3.2:3b`.)*
  - **Option B — Plug in an API Key (Gemini / OpenAI / Groq / OpenRouter)**:
    Edit `.env` before starting:
    ```env
    # For Google Gemini (free tier):
    LLM_PROVIDER=gemini
    GEMINI_API_KEY=your_gemini_api_key_here
    GEMINI_MODEL=gemini-2.0-flash

    # OR for OpenAI / Groq / OpenRouter:
    LLM_PROVIDER=openai
    OPENAI_API_KEY=your_api_key_here
    OPENAI_BASE_URL=https://api.openai.com/v1
    OPENAI_MODEL=gpt-4o-mini
    ```

### Start Everything
```bash
docker compose up --build
```
- **Web App**: `http://localhost:3000`
- **Backend API & Swagger Docs**: `http://localhost:8000/docs`
- On first startup, the backend automatically seeds **demo users** and generates + indexes the **25 sample road-project PDFs** (including contract conditions, technical specs, quality tables, 6 circulars, 8 package-tagged minutes, 2 scanned image-only OCR PDFs, and 2 same-rank conflicting memos).

### Demo Accounts (1-Click Switcher on Login Screen)
| Username | Password | Role | Package Access |
| :--- | :--- | :--- | :--- |
| `admin` | `password123` | `admin` | All + Upload / Replace / Feedback / Metrics |
| `eng_pkg1` | `password123` | `engineer` | `PKG-1` and `all` only (blocked from `PKG-2`, `PKG-3`) |
| `eng_pkg2` | `password123` | `engineer` | `PKG-2` and `all` only (blocked from `PKG-1`, `PKG-3`) |
| `headoffice` | `password123` | `head_office` | All packages |

---

## 2. Tech Stack & Rationale

- **Frontend**: React 18 + TypeScript + Vite + Tailwind CSS — fast streaming SSE UI with split-pane PDF page renderer and coordinate-based passage highlighting.
- **Backend**: Python 3.12 + FastAPI + SQLAlchemy — clean async SSE streaming and background PDF ingestion pipeline.
- **Database & Hybrid Index**: PostgreSQL 16 + `pgvector` (`Vector(384)`) + native `TSVECTOR` GIN full-text index — single ACID store enabling **SQL-enforced access control** alongside hybrid semantic + keyword + exact clause retrieval.
- **PDF Parsing & OCR**: `PyMuPDF` (`fitz`) + `pdfplumber` (keeps whole tables intact in one chunk and extracts structured row/column JSON) + `RapidOCR` (`rapidocr-onnxruntime`) for image-only scanned PDFs with zero external OS binaries.
- **Embeddings**: `fastembed` (`BAAI/bge-small-en-v1.5`, 384-dim ONNX) running locally in CPU memory with zero API key needed (also configurable to `ollama` or `openai`).
- **Default LLM**: `llama3.2:3b` via **Ollama** (or plug-and-play `gemini-2.0-flash` / OpenAI-compatible keys in `.env`).

---

## 3. Architecture & Data Flow

```
Admin Upload / Replace PDF
   │
   ▼
[Ingestion Worker (queued -> processing -> ready / failed)]
   ├── pdfplumber: Extracts tables -> 1 intact chunk + table_json + bbox
   ├── PyMuPDF: Extracts narrative text outside table rects -> clause-aware chunks + bbox
   ├── RapidOCR: Runs on image-only pages (<30 chars text) -> OCR chunks + bbox
   └── FastEmbed: 384-dim embeddings -> stored in PostgreSQL (pgvector + tsvector)

User Question (+ As-On Date + Conversation History)
   │
   ▼
[Query Preprocessor]: Expands follow-ups ("and for DBM?") + Hindi keywords
   │
   ▼
[Hybrid Retriever (PostgreSQL WHERE enforces user packages & effective_date <= as_on_date)]
   ├── Variant A: Exact clause regex & clause_number lookup
   ├── Vector Search (pgvector cosine distance)
   ├── Full-Text Search (tsvector ts_rank_cd)
   ├── Reciprocal Rank Fusion (RRF)
   ├── Bidirectional Amendment Resolver (Latest circular wins as of as_on_date)
   ├── Variant B: Table row/column matcher
   └── Variant D: Same-rank conflict detector
   │
   ▼
[Grounded RAG Generator]
   ├── Insufficient evidence -> "Could not find" + closest accessible passages
   └── Sufficient evidence -> Streams answer + verifies every [Doc, p. X] against retrieved chunks
```

---

## 4. Data Model

- **`users`**: `id`, `username`, `full_name`, `password_hash`, `role` (`admin` | `engineer` | `head_office`), `packages` (`JSONB` array, e.g. `["PKG-1"]`).
- **`documents`**: `id`, `doc_key` (unique), `title`, `filename`, `file_path`, `doc_type`, `authority_rank`, `date_of_issue`, `effective_date`, `package`, `amends_doc_key`, `amends_clause`, `status` (`queued` | `processing` | `ready` | `failed`), `error_reason`, `version`, `is_active`, `page_count`, `ocr_pages_count`.
- **`chunks`**: `id`, `document_id` (FK cascade), `page_number`, `chunk_index`, `chunk_type` (`text` | `table` | `ocr`), `clause_number`, `content`, `table_json` (`JSONB`), `highlight_rects` (`JSONB` normalized `[x0, y0, x1, y1]`), `embedding` (`Vector(384)`), `search_vector` (`TSVECTOR` generated column with GIN index).
- **`conversations` & `messages`**: Multi-turn chat state, `citations` (`JSONB`), `closest_passages`, `conflict_info`, `table_matches`, `not_found`, `as_on_date`, latency (`retrieval_ms`, `llm_ms`, `total_ms`), tokens, and `estimated_cost_usd`.
- **`feedback`**: `message_id`, `user_id`, `rating` (`up` | `down`), `comment`.

---

## 5. Implemented Variants & Stretch Features

- **Variant A (Exact Clause Lookup)**: Queries naming a clause (e.g., *"What does clause 13.3 say?"*) trigger exact `clause_number` + word-boundary SQL retrieval, boosting the clause to rank 1 regardless of vector score and instructing verbatim quotation.
- **Variant B (Table Row/Column Precision)**: Tables are never split during chunking (`pdfplumber`) and include structured `headers` + `rows`. Matching rows are highlighted in the UI below the answer.
- **Variant C ("As On" Date)**: Date selector in the chat header filters all documents and circulars by `effective_date <= as_on_date` directly inside SQL.
- **Variant D (Same-Rank Conflict Handling)**: When two documents of equal `authority_rank` disagree without amending each other (e.g., `Memo A` vs `Memo B` on PKG-1 expansion joints), both positions are surfaced side-by-side with dates and citations.
- **Stretch Features**: Hybrid vector + keyword search (RRF), Hindi query understanding & responses, and per-answer latency + token cost tracking on the Admin screen.

---

## 6. Assumptions

1. Authority hierarchy ranks `circular` (10) > `contract_conditions` / `technical_spec` (20) > `quality_manual` (30) > `minutes` (40). Circulars explicitly name `amends_doc_key` and `amends_clause` at upload time.
2. Package access control treats `"all"` as visible to every authenticated user; package-specific documents (`PKG-1`, `PKG-2`, `PKG-3`) are visible only to `admin`, `head_office`, or engineers assigned to that package.
3. On document replacement (`POST /api/documents/{id}/replace`), existing `chunks` rows are deleted atomically in the same transaction before re-indexing begins, ensuring zero stale answers.
4. Scanned PDFs are detected per page when extracted native text is `< 30` characters and visual elements/images exist, triggering `RapidOCR` at 200 DPI.

---

## 7. Running Tests & Evaluation

### Automated Test Suite (Chunking, Access Control, Amendments, Variants, Grounding)
```bash
docker compose run --rm backend pytest -v
```

### 28-Question RAG Evaluation Script
```bash
docker compose exec backend python /app/eval/run_eval.py
```
Outputs per-question Top-5 Retrieval Hit Rate, Answer Citation Rate, and writes `eval/results.json`.
