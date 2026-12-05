# Screen Recording Script (3–5 Minutes) — Assignment 3: NH-44 Project Document Assistant

**Target Duration**: ~4 minutes 15 seconds (comfortably inside the 3–5 minute window)
**Preparation Before Recording**:
1. Make sure Docker Desktop & Ollama (`ollama list`) are running, and run `docker compose up -d`.
2. Open 3 browser tabs or windows:
   - Tab 1: `http://localhost:3000` (on Login screen)
   - Tab 2: VS Code / terminal open at `d:\Internship_assignment\rodic`
3. Have a sample replacement PDF ready on your Desktop (or copy `sample_data/pdfs/25_Temporary_Diversion_Spec.pdf` / make a 1-page PDF saying `"Temporary diversion width is 7.5 metres"` to demonstrate **Replace a document** live!).

---

## [0:00 – 0:30] Intro & One-Command Setup (30s)
**On Screen**: Terminal showing `docker-compose.yml` and `.env`, then `docker compose ps`.
**Speak**:
> "Hi, this is my submission for Assignment 3: the Project Document Assistant with cited RAG answers for the NH-44 highway project.
> Everything starts with a single command — `docker compose up --build` — spinning up PostgreSQL 16 with `pgvector`, a FastAPI backend, and a React + Vite frontend.
> In `.env`, it defaults to local Ollama (`llama3.2:3b`) and local `fastembed` embeddings, and swapping in a Gemini or OpenAI API key only requires changing two lines in `.env`."

---

## [0:30 – 1:30] How I Built It: Architecture & Key Rules (60s)
**On Screen**: Briefly show these 3 key files in your editor (keep scrolling quick and focused):
1. `backend/app/services/ingestion.py` (point to `find_tables`, `RapidOCR`, and `search_for`)
2. `backend/app/services/retrieval.py` (point to `_accessible_conditions`, `CLAUSE_QUERY_RE`, and `amendment_chains`)
3. `backend/app/services/rag.py` (point to `_extract_and_rewrite_citations` and `not_found`)

**Speak**:
> "Let me quickly show how the tricky parts are engineered:
> First, in `ingestion.py`, PDFs are processed in a background thread (`queued → processing → ready`). Tables are extracted via `pdfplumber` and kept intact as a single chunk with structured JSON rows, while image-only scanned pages automatically trigger `RapidOCR` at 200 DPI. Every chunk also saves normalized bounding boxes so the UI can highlight the exact passage.
> Second, in `retrieval.py`, access control and `as_on_date` filtering happen directly inside the PostgreSQL `WHERE` clause before any chunk ever leaves the database. Search uses hybrid `pgvector` cosine similarity plus `tsvector` full-text search combined with Reciprocal Rank Fusion, plus exact clause matching and bidirectional amendment-chain resolution so the latest active circular always wins.
> Third, in `rag.py`, citations are mapped server-side strictly from retrieved passages — the model can never invent a document name or page number."

---

## [1:30 – 3:45] Live Application Demo (2m 15s)
**On Screen**: Switch to `http://localhost:3000`.

### Step A — Restricted Access Control + Latest Rule Wins (0:45)
1. Click **Site Engineer (PKG-1)** on the 1-click Demo Role Switcher.
2. Click the **"Documents"** tab: point out that `eng_pkg1` only sees `"all"` and `"PKG-1"` documents (`PKG-2` and `PKG-3` minutes are completely hidden).
3. Switch to **"Chat Assistant"** tab.
4. Click or type: **`What is the maximum Aggregate Impact Value and compaction requirement for WMM?`**
   - Point out streaming answer, **both** `[Technical Specifications Roadworks, p. 8]` (old 30% / 98%) and `[Circular 01, p. 1]` (latest 24% / 98.5%) cited, and **what changed** explained.
   - **Click the `[Circular 01, p. 1]` citation**: point out the split-pane **PDF Viewer** opening directly on Page 1 with the yellow highlight box!
5. **Test Variant C ("As On" Date)**: Click **`Pre-Circulars (2025-06-01)`** in the top date bar and ask the same WMM question again.
   - Point out that as of `2025-06-01`, Circular 01 (`2025-09-01`) isn't in force yet, so the bot answers with the original **30% / 98% MDD** rule. Switch back to **Today**.

### Step B — Variants A, B, D + OCR + Access Denial + Follow-up (1:00)
6. **Variant A (Exact Clause)**: Ask **`What does clause 13.3 say word for word?`**
   - Point out exact verbatim clause returned from Page 12 of Contract Conditions; click citation to verify Page 12 highlight.
7. **Variant B (Table) + Follow-up**: Ask **`What is the compaction test frequency and Marshall stability for DBM in Table 2.1?`**
   - Point out the **Matched Table Row(s)** card showing the exact DBM row, then type **`and for BC?`** to demonstrate multi-turn follow-up understanding.
8. **OCR Scanned PDF**: Ask **`What rock socketing depth is required for Borehole BH-7 at Km 18+200?`**
   - Click the citation `[Scanned Geotech Clearance Note (BH-7), p. 1]` to show the rasterized scanned PDF page highlighted via OCR coordinates!
9. **Access Control Denial + No Guessing**: Ask **`What is the toll plaza lane width and ROB compensation at Km 24+600?`** (this exists only in `PKG-2` minutes).
   - Point out that `eng_pkg1` receives **"I could not find an answer to this question in the project documents available to you"** with zero leakage of `PKG-2` data.
10. **Variant D (Same-Rank Conflict)**: Ask **`What is the preset expansion joint gap width for minor bridges in PKG-1?`**
    - Point out the amber **Conflicting Same-Rank Documents** panel displaying both `Memo A (40 mm, 2026-02-10)` and `Memo B (50 mm, 2026-04-20)` side-by-side without picking a winner.
11. Click **Thumbs Up / Thumbs Down**, add a short comment (e.g., `"Verified against Circular 01"`), and submit.

### Step C — Admin Replace Document & Metrics (0:30)
12. Click **Switch User** → log in as **Project Admin** (`admin`).
13. Go to **Documents** → click **Replace** on `Temporary Diversion Road Specification` → upload your updated PDF (or demonstrate the modal & live `queued → processing → ready` status badge). Explain that old chunks are atomically purged so old text can never appear in answers.
14. Go to **Admin Metrics & Feedback** → show the submitted feedback comment and the per-answer **Latency (ms)** & **Token Cost ($)** breakdown.

---

## [3:45 – 4:25] Automated Tests & 28-Question Evaluation (40s)
**On Screen**: Terminal inside `d:\Internship_assignment\rodic`.
Run:
```powershell
docker compose exec backend pytest -v
docker compose exec backend python /app/eval/run_eval.py
```
**Speak**:
> "Finally, here is our automated test suite running against PostgreSQL: all 12 tests pass, verifying table single-chunking, OCR, SQL access filtering, 403 PDF endpoint protection, amendment chains, document replacement purges, Variants A–D, and citation grounding.
> Running our 28-question evaluation script achieves **28/28 (100.0%) Top-5 Retrieval Hit Rate** and **27/28 (96.4%) Citation Rate**.
> Thank you for watching!"
