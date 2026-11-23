# Architecture

> Status: **approved 2026-11-23** (stack locked in DECISIONS.md). Orchestrator = LangGraph state graph. DB = Neon Postgres + pgvector. Updated as components are implemented.
>
> Schema-mapping layer (D10): `rag.schema_docs` (embedded table/column descriptions for schema linking) and `rag.chunks` rows with `doc_type='entity_card'` (table-to-text cards carrying `source_table`/`pk` metadata).

## 1. High-level view

```
                         ┌──────────────────────────────────────────────┐
  React + TS (Vite) ───► │ FastAPI  /api/ask  /api/ingest  /api/health  │ ◄── MCP server (stdio)
  chat · citations ·     └───────────────┬──────────────────────────────┘     tools: search_documents,
  SQL table · trace                      │                                    query_university_data, ask
                                         ▼
                          ┌─────────────────────────────┐
                          │  Query Orchestrator          │  (explicit typed state machine)
                          │  1. Semantic Router          │──► route ∈ {STRUCTURED, UNSTRUCTURED, HYBRID, OUT_OF_SCOPE}
                          └──────┬───────────────┬──────┘
                 STRUCTURED/HYBRID│               │UNSTRUCTURED/HYBRID
                                  ▼               ▼
        ┌──────────────────────────────┐   ┌─────────────────────────────────┐
        │ Structured path              │   │ Unstructured path               │
        │ schema catalog → Text-to-SQL │   │ (HyDE on low confidence)        │
        │ (templates | LLM)            │   │ dense (pgvector, metadata filt.)│
        │ → sqlglot validator          │   │ + keyword (Postgres FTS)        │
        │ → read-only executor         │   │ → Reciprocal Rank Fusion        │
        │ → table-to-text              │   │ → top-k chunks w/ page refs     │
        └──────────────┬───────────────┘   └────────────────┬────────────────┘
                       └──────────────┬─────────────────────┘
                                      ▼
                    ┌──────────────────────────────────────┐
                    │ Evidence Grader (Self-RAG-inspired)  │── insufficient ──► retry (rewrite / HyDE /
                    │ relevance + coverage scoring         │                     relax filters), max 2
                    └──────────────────┬───────────────────┘                     → else ABSTAIN
                                       ▼
                    ┌──────────────────────────────────────┐
                    │ Grounded Generator (LLM or mock)     │
                    │ → citation binding                   │
                    │ → numeric grounding check vs SQL rows│
                    └──────────────────┬───────────────────┘
                                       ▼
                    answer + citations + SQL + rows + pipeline trace
```

## 2. Data stores (single PostgreSQL instance)

| Schema / table | Purpose |
|---|---|
| `uni.students, courses, enrolments, grades, fee_ledger, timetable, departments, faculty, scholarships_awarded` | Structured source of truth |
| `uni.v_*` views | The **only** objects the SQL role may read (approved surface) |
| `rag.documents` | doc_id, title, doc_type (handbook/policy/research/notice), year, department, source path |
| `rag.chunks` | chunk_id, doc_id, page, section, text, `embedding vector(384)`, `tsv tsvector`, metadata jsonb |
| `kg.nodes / kg.edges` (optional M8) | Lightweight knowledge graph |

Roles: `app_admin` (ingestion, migrations) and `app_reader` (SELECT on `uni.v_*` and `rag.*` only).

## 3. Component responsibilities

- **Ingestion**: PyMuPDF extracts text per page and detects tables (`page.find_tables()`). Structure-aware chunking splits on headings and runs ~350–500 tokens with overlap. Tables are serialised row-wise (table-to-text). Chunks are embedded with Sentence-Transformers (`bge-small-en-v1.5`, 384-d, CPU) and the tsvector is filled in.
- **Semantic Router**: embeds the query and compares it with labelled exemplar utterances per route (cosine, centroid + max). Deterministic signals add weight: student/course ID regex, aggregation words ("how many", "total", "average"), policy vocabulary. Low margin between the top two routes → HYBRID. Optional LLM tie-breaker.
- **Text-to-SQL**: (a) a deterministic, parameterised template library for high-frequency intents (works with the mock LLM), and (b) LLM generation from a compact schema catalog (views, columns, descriptions, sample values). Both go through the same **validator**: sqlglot AST → single SELECT, allowlisted views only, no DDL/DML, no dangerous functions, LIMIT enforced. Validation failure → one repair attempt with the error fed back → else abstain.
- **Hybrid retrieval**: dense top-k (pgvector cosine with metadata WHERE filters) ∪ keyword top-k (`ts_rank_cd`) → RRF (k=60). Filters (doc_type, year, department) come from the router/query parser.
- **HyDE**: when top fused score < threshold, or for abstract questions, the LLM writes a hypothetical passage, which is embedded and searched again. It is conditional, not always on (saves latency and avoids drift).
- **Evidence Grader**: scores each evidence item for relevance (similarity + LLM/heuristic judgement) and checks coverage of the query's sub-questions. Sets a decision: answer / retry(strategy) / abstain.
- **Generator**: the prompt contains only the graded evidence with IDs `[D1]`, `[S1]`. The model must cite them. Post-check: every cited ID exists, and every number in the answer appears in the SQL rows or the cited text; on failure, regenerate once or fall back to an extractive answer.
- **LLM layer**: a `LLMProvider` protocol (`complete(messages, *, json_schema=None)`), with `MockProvider` (deterministic, template-based) and `OpenAICompatibleProvider` (covers Groq and Gemini through their OpenAI-compatible endpoints, using httpx). Chosen via `LLM_PROVIDER` env.
- **MCP server**: built with the official `mcp` Python SDK (FastMCP). It exposes the same service functions as the API, read-only.

## 4. Request trace (returned to UI)
`route + scores → sub-queries → SQL (validated) + row count → retrieved chunks with dense/keyword/RRF ranks → grader verdicts → retries → final citations → latency per stage`. This is shown in the UI's "Reasoning trace" panel, which makes the system's behaviour visible to evaluators.
