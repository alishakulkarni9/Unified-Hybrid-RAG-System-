# Unified-Hybrid-RAG-System-
Unified Hybrid RAG system for intelligent retrieval and synthesis across structured and unstructured university data.

---

## University Intelligence Assistant

*Your assistant for university records, academic policies and institutional information.*

A question-answering system demonstrated on a fictional, reproducibly generated university dataset. For each question it decides whether to query the
**student database** (records, fees, enrolments, timetables), the **document collection** (handbook,
policies, research papers), or **both**. It then grades its own evidence, retries when that evidence is weak,
and answers with **verified figures and clickable citations**. When it cannot answer reliably, it says so.

> Example: *"Is student HU2023-0142 eligible for the Merit Excellence Scholarship?"* runs validated SQL
> (CGPA 3.62, overdue balance $1,325.00) and retrieves policy section 2 (CGPA ≥ 3.60, no overdue balance).
> It concludes: **not eligible until the balance is cleared**. Every figure is checked against the evidence.

### Key results (offline deterministic mode, `python -m eval.run_eval`)

| Metric | Result |
|---|---|
| Routing accuracy (37 labelled questions, 4 routes) | **94.6 %** at a median of 17 ms (no LLM call) |
| Routing on natural, ID-free student questions (38) | **97.4 %** (was 73.7 % before natural intake) |
| Text-to-SQL execution accuracy, 32 unseen questions | **31 / 32** dynamic LLM SQL vs 24 / 32 previous template-first pipeline (gpt-oss-120b, 1 run) |
| Structured exact-match vs ground-truth SQL | **100 %** |
| Retrieval Recall@5 (dense / keyword / hybrid RRF) | 1.00 / 0.94 / **1.00** |
| Eligibility verdicts, LLM mode (hybrid subset) | **4 / 4 correct**; calculations 3 / 3; grounded 7 / 7 |
| Expected fact present in answer evidence | **100 %** |
| Abstention accuracy (out-of-scope + unsafe) | **100 %** |
| Answers passing the numeric grounding check | **100 %** |
| Automated tests (`pytest`) | **145 passed** |

## Features → techniques

| Capability | How it is implemented |
|---|---|
| **Semantic router** | bge-small exemplar embeddings plus deterministic signals (IDs, aggregation, record and policy terms). Student **names** are resolved to IDs; students who **describe themselves** ("I'm a third-year CS student with a 3.8 GPA") get records + policy; "my balance" without identity asks for the student ID. A safety guard blocks injection and DML attempts before any retrieval. |
| **Text-to-SQL** | **Dynamic LLM SQL for every structured question**: schema context read from the live catalogue (columns, keys, FK join paths, real values), name → key linking, business glossary + 2 governed views, JSON plan with stated assumptions, validation (AST, allowlist, column existence, LIMIT), EXPLAIN cost guard, ≤ 2 self-repairs. Templates only offline / as fallback. Hybrid questions about a named student always include the complete record. |
| **SQL safety (4 layers)** | sqlglot AST validator (single SELECT, table allowlist, function denylist, enforced LIMIT) → `SET LOCAL ROLE app_reader` (SELECT-only grants) → `READ ONLY` transaction → `statement_timeout`. |
| **Hybrid search** | pgvector HNSW cosine search plus Postgres full-text search (`ts_rank_cd`), fused with Reciprocal Rank Fusion. Shared metadata filters (doc type, department). |
| **Tabular RAG / table-to-text** | PDF tables are extracted cell by cell and turned into one sentence per row, with column headers repeated. SQL results become key-value facts or markdown tables. |
| **Schema mapping** | Entity cards (courses, faculty, departments, programmes, scholarships) are generated from SQL rows and embedded, tagged with `source_table` and `pk`. An embedded schema catalogue is used for schema linking. |
| **Self-RAG-inspired grading** | An LLM critic plus a heuristic critic grade each passage. Insufficient evidence leads to a retry (HyDE, then relaxed filters, at most 2), then a partial answer or abstention. |
| **HyDE** | A hypothetical passage is embedded only on the retry path, when the first retrieval was weak. |
| **Graph RAG** | A networkx graph (faculty→teaches→course, faculty→authored→paper, …) expands seed entities by 2 hops for multi-hop questions. |
| **Grounded synthesis** | The prompt enforces citations and requires figures to be copied exactly. A post-check verifies every number against the evidence (exact match or a simple derivation such as 4,900 × 75% = 3,675). |
| **Orchestration** | A LangGraph state machine with conditional edges and a per-stage trace, shown in the UI. |
| **LLM independence** | LangChain chat models: Groq gpt-oss-120b first, falling back to gpt-oss-20b and then Gemini, or a deterministic offline mode. |
| **MCP** | MCP Python SDK v2 server with 3 read-only tools: `ask_university`, `search_documents`, `query_university_data`. |
| **Frontend** | React + TypeScript + Vite + Tailwind. A clean chat UI with readable answers (summary, key facts, policy, eligibility criteria table, conclusion), citation chips, separate database / index / AI status, a collapsible sidebar, and PDF upload. Each answer has an optional inspector (*View how this answer was generated*): classification, checks, SQL + rows, passages with dense/keyword/RRF ranks, graph, full trace. |

Architecture: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) · File-by-file walkthrough: [docs/CODEBASE_WALKTHROUGH.md](docs/CODEBASE_WALKTHROUGH.md) · Decisions: [docs/DECISIONS.md](docs/DECISIONS.md) · Tests & audit: [docs/TESTING.md](docs/TESTING.md)

## Setup (Windows / PowerShell; Python 3.12, Node 18+)

```powershell
# 1. Configure secrets (never commit .env)
copy .env.example .env        # then set DATABASE_URL_ADMIN (Neon, pgvector) and GROQ_API_KEY

# 2. Backend dependencies
python -m venv .venv          # use Python 3.12 ('py' may default to a newer version)
.venv\Scripts\pip install -r backend\requirements.txt

# 3. Build the data reproducibly (schema + seeded records + generated PDFs), then index it
cd backend
..\.venv\Scripts\python -m data_gen.generate_all
..\.venv\Scripts\python -m app.ingestion.run

# 4. Frontend dependencies
cd ..\frontend
npm install
```

## Run

```powershell
# Terminal 1 — API (http://localhost:8000/docs)
cd backend
..\.venv\Scripts\python -m uvicorn app.api.main:app --port 8000

# Terminal 2 — UI (http://localhost:5173)
cd frontend
npm run dev
```

The **Offline mode** toggle in the UI header (or `LLM_PROVIDER=mock`) runs the whole pipeline without an LLM.

## Test & evaluate

```powershell
cd backend
..\.venv\Scripts\python -m pytest                          # 145 tests (unit, safety, routing, Text-to-SQL, retrieval, hybrid, end-to-end)
..\.venv\Scripts\python -m eval.smoke_test --llm           # 2-minute pre-demo check (8 checks)
..\.venv\Scripts\python -m eval.run_routing_natural        # routing on natural ID-free questions (no LLM)
..\.venv\Scripts\python -m eval.run_sql_eval --provider groq  # Text-to-SQL execution accuracy (uses LLM quota)
..\.venv\Scripts\python -m eval.run_eval --provider mock   # metrics -> eval/results/latest_mock.json
```

## MCP server

```powershell
cd backend
..\.venv\Scripts\python -m app.mcp_server                  # stdio transport
npx @modelcontextprotocol/inspector ..\.venv\Scripts\python -m app.mcp_server   # interactive inspector
```

## Repository layout

```
backend/
  app/api            FastAPI endpoints (/api/ask, /api/health, /api/documents, upload, schema, pipeline graph)
  app/pipeline       LangGraph orchestration, grading, grounding verification, prompts
  app/routing        semantic router, entity extraction, safety guard
  app/structured     templates, schema linking, LLM Text-to-SQL, sqlglot validator, table-to-text
  app/retrieval      dense + keyword + RRF hybrid search
  app/ingestion      PyMuPDF parsing, structure-aware chunking, schema-mapping entity cards
  app/graph_kg       knowledge graph (Graph RAG)
  app/llm            provider-independent LLM layer
  app/mcp_server.py  MCP tools
  data_gen/          seeded data and PDF generation (single source of truth: university.py)
  db/schema.sql      schemas, pgvector/FTS indexes, read-only role
  eval/              golden set and evaluation harness
  tests/             pytest suite
frontend/            React + TS + Vite + Tailwind UI
docs/                architecture, decisions, testing, demo guide, prompt log, status
```

All people, records and documents are **fictional** and generated reproducibly (`SEED=42`).
