# Architecture

> Status: **implemented and verified (2026-11-24)**. Stack locked in [DECISIONS.md](DECISIONS.md).

## 1. System overview

```
 React + TS (Vite, :5173) ──/api proxy──► FastAPI (:8000) ◄── MCP server (stdio): ask_university,
 chat · history · citations · dark mode ·    │                  search_documents, query_university_data
 plain-language evidence inspector           ▼
                                   LangGraph state machine (app/pipeline/graph.py)
 ┌───────┐   structured/hybrid   ┌────────────┐  hybrid   ┌──────────────┐   ┌──────────┐   ┌───────┐
 │ route │──────────────────────►│ structured │──────────►│ unstructured │──►│ graph_ctx│──►│ grade │
 └───┬───┘   unstructured        └─────┬──────┘ structured└──────▲───────┘   └──────────┘   └──┬────┘
     │  ────────────────────────────────┼────────────────────────┘ ▲ retry (HyDE → relax filters, ≤2)│
     │ out_of_scope / unsafe            └──────────────────────────┼──────────────────────────────►│
     ▼                                                             └───────────────────────────────┤
 ┌─────────┐                                   ┌──────────┐    ┌────────┐  ungrounded & LLM: regen once
 │ abstain │◄──────────── no evidence ─────────│ generate │───►│ verify │──► END
 └─────────┘                                   └──────────┘    └────────┘
```

## 2. Stages

| Stage | Module | What happens |
|---|---|---|
| **Route** | `routing/router.py`, `routing/entities.py` | `analyze()`: safety guard (DML / prompt-injection regex) → entity extraction (student IDs, course codes, departments, scholarships, faculty) → **student names resolved to IDs** → bge-small embedding, top-3-mean cosine similarity to ~50 labelled exemplars + signal boosts (IDs, aggregation, record and policy terms, **self-described student**, **own-records request**). Hybrid needs an anchor: an ID, a resolved name, or facts the student states about themselves. "My balance" without identity → asks for the student ID; ambiguous names → asks which student. Low similarity with no entities → out_of_scope. Measured: 94.6% (original set), 97.4% (natural ID-free set). |
| **Structured** | `structured/*` | **Dynamic LLM Text-to-SQL for every structured question when an LLM is configured:** value linking (mentions → exact keys) → schema context from the live catalogue (typed columns, PK/FK, real categorical values, FK join paths, two governed views, business glossary) → Groq returns a JSON plan `{intent, tables, assumptions, sql}` → **validator** (AST, allowlist, functions, column existence, LIMIT) → **EXPLAIN cost guard** → read-only execution → checks (empty result, missing record keys) → **≤ 2 repairs** with the exact error. On the hybrid route the SQL returns policy-testable facts, never verdicts. Parameterised templates run offline (mock) and as a labelled fallback when the LLM fails. |
| **Unstructured** | `retrieval/hybrid.py` | pgvector cosine top-3k ∪ FTS `ts_rank_cd` (OR-query of content words) top-3k → RRF (k=60) → top-k. Shared filters (`doc_type`, `dept`, `doc_ids`). A research-intent query adds a `doc_type=research` filter. |
| **Graph RAG** | `graph_kg/knowledge_graph.py` | In-memory MultiDiGraph: department / faculty / course / programme / scholarship / document nodes. Seeds = question entities + retrieved research documents. 2-hop expansion yields facts like `Prof. Priya Raman —TEACHES→ DS510 …`. |
| **Grade** | `pipeline/graph.py:grade` | Candidate passages are graded by the LLM critic (JSON), or by a heuristic critic (absolute floor + closeness to the best hit + keyword support). Hits with very high similarity survive an LLM veto. Decision: generate / retry (`hyde` → `relax_filters`, or `fallback_unstructured` when no SQL intent matched) / partial / abstain. |
| **Generate** | `pipeline/prompts.py` | The evidence block is labelled `[S#]` (SQL, including the query text), `[D#]` (passage with page/section or source table), `[G1]` (graph facts). The prompt enforces citations, copying figures exactly, the policy → record → conclusion pattern, and "not verifiable" instead of guessing. Without an LLM, a deterministic extractive composer is used. Any LLM error also degrades to extractive. |
| **Verify** | `pipeline/grounding.py` | Every number above 10 in the answer must appear in the evidence or the question, or be derivable from two evidence numbers (+, −, ×, ÷, %). Citation IDs are checked against the evidence block. Failure → one stricter regeneration. |

## 3. Data model (single Neon Postgres database)

| Schema | Tables | Notes |
|---|---|---|
| `uni` | departments, programmes, faculty, students, courses, enrolments, fee_ledger, timetable, scholarships, scholarship_awards | Seeded from `data_gen/university.py` (the same constants render the policy PDFs, so documents and DB agree) |
| `rag` | documents, chunks (`vector(384)` HNSW + generated `tsvector` GIN), schema_docs | chunk_type ∈ prose / table / entity_card |
| roles | `app_reader` (NOLOGIN, SELECT on `uni.*` only, no access to `rag`) | The app assumes it per query with `SET LOCAL ROLE` |

## 4. Ingestion (`python -m app.ingestion.run`)
PyMuPDF line-level parsing (heading = font size ≥ median + 1.5 pt) → `find_tables()` with **cell-by-cell glyph reconstruction** (preserves `$14,500.00`, `0.87`) → NFKC normalisation (ligatures) → section-aware chunks (~170 words, contextual header `title — section` embedded) + table-to-text chunks → entity cards from SQL → schema catalogue. Uploads via `POST /api/documents/upload` use the same path.

## 5. API
`POST /api/ask {question, provider?}` → `{answer, route, route_detail, abstained, partial, grounded, verification, retries, sources[], trace[], llm, total_ms}`.
Also `GET /api/health`, `GET /api/documents`, `POST /api/documents/upload`, `GET /api/schema`, `GET /api/pipeline/mermaid` (LangGraph diagram for slides).
