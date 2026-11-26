# Codebase Walkthrough

How the University Intelligence Assistant works, file by file, and how a question becomes a cited answer.
Written for a developer or evaluator reading the code for the first time. (Verified against the code on 2026-11-23.)

---

## 1. The big picture

```
 Browser (React + TS, Vite :5173)
   App.tsx ── api.ts ──► /api/* (Vite dev proxy) ──► FastAPI (:8000)  app/api/main.py
                                                         │
                                                         ▼
                                     LangGraph pipeline  app/pipeline/graph.py
   ┌──────────┐  ┌─────────────────┐  ┌──────────────────┐  ┌──────────┐  ┌───────┐  ┌──────────┐  ┌────────┐
   │  route   │─►│   structured    │─►│   unstructured   │─►│ graph_ctx│─►│ grade │─►│ generate │─►│ verify │
   │ router.py│  │ structured/*    │  │ retrieval/hybrid │  │ graph_kg │  │       │  │ llm/*    │  │grounding│
   └────┬─────┘  └───────┬─────────┘  └────────┬─────────┘  └──────────┘  └───┬───┘  └──────────┘  └────────┘
        │ out of scope   │ SQL (read-only)     │ pgvector + FTS                 │ retry ↺ / abstain
        ▼                ▼                     ▼                                 ▼
     abstain      Neon Postgres: uni.* (records)   rag.* (documents, chunks, embeddings, schema catalogue)
```

Three external dependencies:
* **Neon PostgreSQL** with **pgvector**: the only data store. It holds both the relational records and the vector/keyword index.
* **Sentence-Transformers `BAAI/bge-small-en-v1.5`**: a local CPU model for embeddings, used by both ingestion and querying.
* **An LLM through LangChain**: Groq `gpt-oss-120b`, falling back automatically to Groq `gpt-oss-20b` (separate quota) and then Gemini 2.5 Flash. Optional. Without it, every stage uses a deterministic path.

The same pipeline is exposed three ways: the REST API (used by the UI), the MCP server (`app/mcp_server.py`), and the
evaluation harness (`eval/run_eval.py`). All three call `pipeline.graph.run()`.

---

## 2. Lifecycle of one question (worked example)

**Question:** *"Is student HU2023-0142 eligible for the Merit Excellence Scholarship?"*

| # | Where | What happens | Data produced |
|---|---|---|---|
| 1 | `frontend/src/App.tsx → ask()` | A turn `{id, question, pending}` is appended. `api.ask()` POSTs `{question, provider?}`. `provider:"mock"` is sent only when the user forces offline mode. | HTTP request |
| 2 | `app/api/main.py → ask()` | Validates the length (3–600 chars) and the provider name, then calls `run(question, provider)`. It is a sync endpoint, so FastAPI runs it in a thread pool. | – |
| 3 | `pipeline/graph.py → run()` | `get_llm(provider)` returns a cached LLM object. A compiled LangGraph is cached per LLM. `invoke({"question", "trace": []})`. | `State` dict |
| 4 | **route** → `routing/router.py:analyze` → `entities.py:extract` + `value_linking.link_values` | Student **names** in the question are resolved to IDs ("Aarav Sharma" → HU2023-0142; duplicates reported as ambiguous). Regexes find `HU\d{4}-\d{4}` (student IDs), valid course codes, department aliases, scholarship aliases and faculty surnames. | `Entities(student_ids=["HU2023-0142"], scholarships=["SCH-MERIT"])` |
| 5 | **route** → `routing/router.py:route` | (a) Safety guard regex: DML / "ignore previous instructions" → out_of_scope. (b) Embed the question and compute the top-3 mean cosine similarity against ~50 labelled exemplars per route. (c) Add signal boosts (ID +0.05; record terms +0.03; policy terms +0.03; record+policy → hybrid +0.06). (d) Natural-intake boosts: a student named or self-described + policy terms → hybrid +0.05. (e) Rules: structured and unstructured within 0.015 → hybrid. Hybrid needs an anchor (ID, resolved name or stated personal facts), otherwise the better single route. "My records" without identity → structured with `needs_identity` (asks for the ID). Low similarity and no entity → out_of_scope. | `route=hybrid`, scores, signals, reason |
| 6 | **structured** → `structured/service.py:resolve_students` | `SELECT student_id FROM students WHERE student_id = ANY(...)`. If an ID doesn't exist, the pipeline jumps to grade → abstain ("No student record exists for …"). | `found=[HU2023-0142]` |
| 7 | **structured** → `retrieve_structured(hybrid=True)` → `text_to_sql.py:text_to_sql` | (LLM mode) `value_linking.link_values` maps "HU2023-0142" → `students.student_id` and "Merit Excellence Scholarship" → `SCH-MERIT (award_type merit)`. `schema_context.rank_tables` orders tables (linked tables + embedding ranking + the governed views), `join_paths` gives FK join conditions, `describe` renders typed columns with real values. Groq returns JSON `{intent, tables, assumptions, sql}`; because the route is hybrid, `HYBRID_CONTEXT` asks for the **facts a policy could test**, never a verdict. The SQL passes `validate_sql(schema=…)` (AST + column existence), `plan_cost` (EXPLAIN, cap 1M), then `run_readonly`. Empty results / missing keys / errors trigger at most 2 repairs. (Offline mode: `templates.match_templates` → `student_fee_balance` + `student_profile`, parameterised `%(sid)s`.) | `S1`: one row joining `students`, `programmes`, `v_student_fee_status`, `v_student_current_load`, `scholarship_awards` (CGPA 3.62, full_time, year 4, outstanding 1325.00, overdue 1325.00, 69 days) + stated assumptions + attempt log |
| 8 | `db.run_readonly` | Inside one transaction: `SET TRANSACTION READ ONLY`, `SET LOCAL statement_timeout`, `SET LOCAL ROLE app_reader` (SELECT-only on `uni.*`), `SET LOCAL search_path = uni`, execute, `fetchmany(200)`, always roll back. Decimals become floats and dates become ISO strings. | `{columns, rows, row_count, ms}` |
| 9 | `_guard_records` | For queries whose **outer** query filters on `student_id` (AST check `validator.outer_student_filter`; templates use a regex), any row of another student is dropped (logged as `record_guard`). Comparison queries ("higher CGPA than HU2023-0142", the ID only inside a subquery) keep their rows. | – |
| 10 | **unstructured** → `retrieval/hybrid.py:hybrid_search` | Dense: `1 - (embedding <=> q)` with the HNSW index, top 24. Keyword: an OR-tsquery of content words, `ts_rank_cd`, top 24. Fused by `rrf_fuse` (k=60), top 8. | 8 `Hit`s with dense/kw ranks + RRF |
| 11 | **graph_ctx** → `graph_kg/knowledge_graph.py:graph_facts` | Seeds = the scholarship entity (`sch:SCH-MERIT`) plus any retrieved research documents. 2-hop expansion over the networkx graph. | `SCH-MERIT —DEFINED_IN→ Scholarship policy` |
| 12 | **grade** | Relevance critic. With an LLM, one JSON call ("which passages help answer ANY part"); passages with similarity ≥ 0.72 survive a veto. Offline: absolute floor + near the best hit, or strong keyword support (≥ 30% of the best FTS score). Then the decision: SQL needed and present? Documents needed and present? → generate / retry (HyDE → relax filters) / partial / abstain. | `relevant=[policy §2, catalogue card]`, `decision=generate` |
| 13 | **generate** | `evidence_block` labels evidence `[S1]` (with its SQL), `[S2]`, `[D1..]` (with page/section), `[G1]` (only if relevant). LLM prompt: `pipeline/prompts.py:ANSWER_SYSTEM` plus today's date. Without an LLM, `extractive_answer` builds a summary, a Field/Value table and quoted policy lines. | Markdown answer with citations |
| 14 | **verify** → `pipeline/grounding.py` | Every number > 10 in the answer must appear in the evidence or the question, or be derivable from two evidence numbers (+ − × ÷ %). Citation IDs must exist. If ungrounded and an LLM is present: regenerate once with a stricter instruction. | `{grounded, checked, derived, unsupported, citations}` |
| 15 | `to_response` | Builds the API JSON: answer, route + detail, sources (SQL rows, passages with scores, graph if cited), trace (every node appends timed steps), `generation_mode`, `entities`, `graph`. | Response JSON |
| 16 | `AnswerCard.tsx` | Renders the markdown. `[S1]` becomes a clickable chip. A cited-sources row. "View how this answer was generated" opens `Inspector.tsx` for **this** response only. | UI |

Result (LLM mode, verified 2026-11-23): **not eligible**. CGPA 3.62 ✅, full-time ✅, year 4 ✅, **overdue balance $1,325.00 ❌**,
integrity record ❔ not verifiable. Cites [S1], [S2], [D2].

Two shorter flows:
* **Structured only:** "What is the outstanding fee balance for HU2023-0142?" → route structured → steps 6–9 → grade (SQL present) → generate → verify. No document retrieval.
* **Unstructured only:** "What percentage of tuition is refunded in week 3?" → route unstructured → step 10, with the research filter off → the `table` chunk of the refund schedule ("Withdrawal date: Weeks 3-4; Tuition refunded: 50%") ranks first.

---

## 3. Backend modules

### 3.1 Configuration and database
| File | What / why | Called by → calls | In / out |
|---|---|---|---|
| `app/config.py` | Loads the repo-root `.env` with python-dotenv into a frozen `Settings` dataclass. Holds path constants (`DOCS_DIR`, `UPLOAD_DIR`). Secrets never appear in code. | Everything | env → `settings` |
| `app/db.py` | `get_pool()`: a psycopg 3 `ConnectionPool` with `prepare_threshold=None` (safe behind Neon's pgbouncer) and the pgvector adapter registered. `run_readonly()` is the hardened executor (step 8). `query()` is the internal read path used by retrieval. `admin_connect()` is an autocommit connection for DDL and ingestion. | API, retrieval, structured, ingestion → psycopg | SQL → rows |
| `db/schema.sql` | Idempotent: drops and recreates the `uni` and `rag` schemas. HNSW index on `rag.chunks.embedding` (cosine ops). `tsv` is a **generated column** (`to_tsvector(section ‖ content)`) with a GIN index. Creates the `app_reader` NOLOGIN role, grants it SELECT on `uni.*` only, and `GRANT app_reader TO CURRENT_USER` so the app can `SET LOCAL ROLE`. | `data_gen/generate_all.py` | – |

**Tables.** `uni.departments ← programmes ← students → enrolments → courses → faculty → departments`;
`students → fee_ledger` (charges positive, payments and scholarship credits negative, so the **balance is the SUM**);
`students → scholarship_awards → scholarships`; `courses → timetable`.
`rag.documents (doc_id, doc_type ∈ handbook|policy|research|entity_card|uploaded, dept_id, year, metadata jsonb)` ← `rag.chunks (page, section, chunk_type ∈ prose|table|entity_card, content, metadata jsonb, embedding vector(384), tsv)`;
`rag.schema_docs (table_name, description, ddl, embedding)`.

### 3.2 Data generation (`backend/data_gen/`)
* `university.py` is the **single source of truth**: departments, programmes and fees, faculty, courses (plus PG project courses), scholarships and criteria, grade scale, refund schedule, and fixed demo students. Both the DB rows and the PDF text are rendered from it, so they cannot disagree.
* `structured.py:generate(seed)` produces seeded students, enrolments, grades, fee ledger, awards and timetable. CGPA is **computed** from generated grades, not random. `rng2` is a separate stream for later additions, so existing seeded values never shift.
* `documents.py` renders HTML to PDF with PyMuPDF's `Story` API: handbook, fee/refund policy, scholarship policy, integrity policy and 3 research papers, with real HTML tables. Writes `manifest.json` (doc metadata incl. authors).
* `generate_all.py` applies the schema, bulk-loads with `COPY`, resets sequences, and renders the PDFs.

### 3.3 Ingestion: how documents become searchable (`app/ingestion/`)
1. `pdf_parser.py:parse_pdf` works line by line on `get_text("dict")`. A font-size change starts a new element, and a line ≥ median + 1.5 pt is a **heading**. `page.find_tables()` finds tables, whose text is excluded from prose. Each cell is rebuilt from its glyphs ordered by position (`_cell_text`), because `extract()` scrambled punctuation. Text is NFKC-normalised (ligatures). Output: ordered `Element(heading|paragraph|table)`.
2. `chunker.py:chunk_elements` groups paragraphs **within a section** up to ~170 words (hard split with a 20-word overlap). Headings start new chunks. `table_to_text` writes one sentence per row with the headers repeated ("Programme: MBA; Annual tuition: $21,000.00."). Each chunk's **embedding text** is prefixed with `title — section` (a contextual header).
3. `schema_mapping.py`: `entity_cards()` turns SQL rows into prose cards (course: department, instructor, credits, capacity, current enrolment, schedule; faculty: research area and courses taught; …) tagged `{source_table, pk}`. `schema_catalog()` builds one description plus compact DDL per table.
4. `run.py` embeds (bge passages, normalised) and writes `rag.documents` and `rag.chunks` in one transaction per document. Also `ingest_pdf()` (used by `/api/documents/upload`) and `ingest_schema_catalog()`.

**How structured data becomes queryable:** (a) directly through SQL templates or LLM SQL, (b) semantically through entity cards in the
same vector index ("which course is about vector databases?" finds DS520's card), (c) through `rag.schema_docs` for schema linking.

### 3.4 Embeddings (`app/embeddings.py`)
An `lru_cache`'d SentenceTransformer, loaded from the local cache first (no network at demo time). Passages are embedded as-is.
Queries get bge's instruction prefix. All vectors are L2-normalised, so cosine = dot product.

### 3.5 Routing (`app/routing/`)
`entities.py` handles deterministic extraction (see step 4); course codes are validated against the catalogue.
`router.py` holds `EXEMPLARS` (16 structured, 15 unstructured, 10 hybrid, 8 out-of-scope), the regex signals `AGG / RECORD / POLICY / UNSAFE` plus the natural-intake signals `FIRST_PERSON / STATED_FACT / OWN_RECORD / RULE_Q`, and `SemanticRouter.route()` (step 5). The exemplar matrices are embedded once (cached `get_router()`).

**`analyze(question)` is the intake entry point** used by the pipeline: `extract()` → student **names** resolved to IDs with `structured/value_linking.py` (ambiguous names reported) → `route()`. A joint (hybrid) route needs an *anchor*: a student/course identified by ID **or name**, or a **self-described** student ("I'm a third-year CS student with a 3.8 GPA", "my CGPA is 2.9"). Hypotheticals ("if my CGPA drops…") stay policy questions. "What is *my* balance?" without identity sets `needs_identity`, and the structured node asks for the student ID instead of guessing. `RouteDecision.nearest` = the most similar exemplar per route (shown in the UI as "closest known question type").

### 3.6 Structured retrieval (`app/structured/`)
| File | Role |
|---|---|
**With an LLM, every structured question goes through dynamic Text-to-SQL. Templates are used only offline (mock) or as a
labelled fallback when the LLM fails.** Call chain: `graph.structured()` → `service.retrieve_structured()` →
`text_to_sql.text_to_sql()` → (`value_linking.link_values`, `schema_context.rank_tables/join_paths/describe`, `glossary`) →
`llm.complete()` → `validator.validate_sql()` → `text_to_sql.plan_cost()` → `db.run_readonly()` → checks/repair →
`TextToSqlResult` → `service._from_llm()` → `SqlEvidence` → `_guard_records()`.

| File | Role |
|---|---|
| `text_to_sql.py` | The engine. `build_prompt` = date + term, (hybrid context), ranked typed schema, FK join conditions, glossary, resolved values, question. `SYSTEM` asks for JSON `{intent, tables, assumptions, sql}` (or `sql: null` + reason when the schema cannot answer). `parse_response` tolerates fences / bare SQL. Loop (≤ 1 + `SQL_MAX_REPAIRS` LLM calls): validate (AST + columns) → `plan_cost` (EXPLAIN; cost of the node below the enforced LIMIT; cap `SQL_MAX_PLAN_COST`) → execute read-only → `empty_result` (model must fix or return the same SQL = `confirmed`) → `missing_record_keys` (non-aggregate rows over students/courses/faculty must expose their key, adapted from RAGFlow's provenance repair). Every attempt is logged with outcome, error, rows, cost, ms. |
| `schema_context.py` | `get_schema()` (cached, warmed at API start-up) reads `information_schema` + `pg_constraint`: columns, types, PKs, FKs, the two views (logical key `student_id`), and distinct values of low-cardinality text columns (≤ 12). Builds an FK `networkx.Graph`. `rank_tables` = linked tables + embedding similarity over `rag.schema_docs` (read-only) + views after `students`; all tables are kept. `join_paths` = Steiner tree over the FK graph. `describe` = full detail for the top 7 tables, compact for the rest (token budget). |
| `value_linking.py` | Cached catalogues (departments, programmes, faculty, courses, scholarships + award_type, student full names). Word-boundary matching in Python → `Link(mention, table, column, value, label)`; uses `entities.py` aliases (e.g. "computer science" → CSE). Duplicate student names are returned as `ambiguous`, never resolved. |
| `glossary.py` | One definition per business concept (current term, default population = all students, outstanding balance = all terms, "enrolled", department ownership, averages rounded to 2 dp). |
| `db/views.sql` | `v_student_fee_status` (outstanding / current-term / overdue balance, days overdue, paid, credits, late fees, as_of_date) and `v_student_current_load` (current courses, credits, average attendance), granted to `app_reader`. Applied by `generate_all` or `python -m data_gen.apply_views`. |
| `validator.py` | sqlglot AST guard: exactly one statement, root is a Query, no forbidden node types (DML/DDL/SET/COPY/GRANT/locks…, also inside CTEs), tables only `uni.<allowlist incl. the 2 views>` or CTE names, functions not `pg_*`, not on the denylist, unknown functions only from a small allowlist, **column existence** via `sqlglot.optimizer.qualify` when a schema is passed, LIMIT added or clamped to `SQL_MAX_ROWS`. `outer_student_filter` (AST) for the record guard. |
| `service.py` | `retrieve_structured(question, ents, llm, trace, hybrid)`: mock → templates; LLM → `text_to_sql`; `ok` → `SqlEvidence(source="llm")` whose `text` starts with the intent and assumptions; `unanswerable` → no evidence (no template guess); failure → `template_fallback`. `resolve_students`, `_guard_records`, `table_to_text`. |
| `templates.py` | 12 parameterised templates (offline mode + fallback). Entity templates (student fee balance incl. overdue / profile / current courses / timetable / grades; course overview / timetable) and aggregates. |

### 3.7 Hybrid retrieval (`app/retrieval/hybrid.py`)
* `dense_search`: pgvector cosine distance `<=>`, `ORDER BY` distance using the HNSW index, `sim = 1 - distance`.
* `keyword_query`: lower-cased content words minus stop-words (including generic verbs such as "use", found in the audit) joined with `|`. **OR semantics**, so partial matches count and ranking rewards more matches.
* `keyword_search`: `to_tsquery('english', …)` (stemming), `tsv @@ q`, `ts_rank_cd(tsv, q, 32)`. This is **not BM25** (no IDF saturation); it is labelled "keyword/FTS".
* `rrf_fuse`: `score = Σ 1/(k + rank)` over the dense and keyword rankings (k=60). Unit-tested.
* Filters (`doc_types`, `exclude_doc_types`, `dept`, `doc_ids`) are applied identically to both legs. The pipeline currently uses `doc_types=["research"]` for research-intent questions. `dept` is exposed but not set by the pipeline.
* Deduplication is by `chunk_id` (the hits dict). There is **no near-duplicate removal**: an entity card and a policy table can both state the same fact, which is harmless but uses context.
* Top-k: each leg returns 3×k candidates; the fused list is cut to k=8; grading keeps at most 5.

### 3.8 Knowledge graph (`app/graph_kg/knowledge_graph.py`)
A networkx `MultiDiGraph` built once from SQL plus document metadata: `faculty -MEMBER_OF→ department`, `faculty -TEACHES→ course`,
`course -OFFERED_BY→ department`, `department -OFFERS→ programme`, `faculty -AUTHORED→ document`, `scholarship -DEFINED_IN→ policy`.
`graph_facts(ents, doc_ids)` seeds from question entities and retrieved research documents and expands 2 hops. The facts become `[G1]` **only if
`graph_is_relevant()`** (seeded by a question entity or a passage graded relevant).

### 3.9 Pipeline (`app/pipeline/`)
* `graph.py`: the `State` TypedDict (`trace` uses an `operator.add` reducer, so each node appends steps). `make_nodes(llm)` builds the 8 node functions, and `build_graph` wires them with conditional edges (see the ARCHITECTURE diagram). `run()` caches compiled graphs per LLM. `to_response()` is the API contract.
* `prompts.py`: `ANSWER_SYSTEM` (answer-first format, criteria table, ✅/❌/❔, exact figures, no guessing, trust SQL ordering, overdue from explicit fields), `GRADE_SYSTEM`, `HYDE_SYSTEM`.
* `grounding.py`: number extraction strips citations, student IDs, course codes and terms first; derivation search over pairs of evidence numbers.

### 3.10 LLM abstraction (`app/llm/provider.py`)
`LLM` (base, `available=False`, the mock) and `LangChainLLM`: `ChatGroq` for `GROQ_MODEL` (default gpt-oss-120b) and
`GROQ_FALLBACK_MODEL` (default gpt-oss-20b), both with `reasoning_effort=low`, then `ChatGoogleGenerativeAI`, combined in that order
with LangChain `.with_fallbacks()` (Gemini first when `LLM_PROVIDER=gemini`). `complete(system, user)` returns plain text (handles list content,
strips `<think>`). `get_llm()` is cached and **never raises**: a misconfigured provider falls back to the mock. Every caller also catches LLM errors
(grading → heuristic, HyDE → lexical rewrite, SQL → templates, generation → extractive). The mock **does not fake LLM text**: it
switches each stage to its deterministic algorithm.

### 3.11 API (`app/api/main.py`)
`lifespan` warms the DB pool, embedding model, router and graph. Endpoints: `POST /api/ask`, `GET /api/health` (separate measured
`database`, `index`, `llm_status` objects plus legacy fields), `GET /api/documents`, `POST /api/documents/upload` (PDF → `ingest_pdf`),
`GET /api/schema`, `GET /api/pipeline/mermaid` (the LangGraph diagram). CORS allows the Vite origin.

### 3.12 MCP server (`app/mcp_server.py`)
MCP Python SDK **v2** `MCPServer` with three read-only tools: `ask_university` (full pipeline, returns answer + cited sources),
`search_documents` (hybrid search with an optional doc_type), `query_university_data` (structured path: returns SQL + rows). Runs over stdio.

### 3.13 Tests and evaluation
* `tests/test_sql_safety.py`: 24 unsafe statements rejected, LIMIT handling, CTE/join allowed, every template validates.
* `tests/test_units.py`: grounding, citation normalisation, table-to-text, entity extraction, template matching.
* `tests/test_router.py`: held-out routing accuracy ≥ 85%; safety guard; self-described students → hybrid; hypotheticals → policy; name → ID → hybrid; "my balance" → asks for ID; ambiguous name → asks which student; named student gets their record.
* `tests/test_text_to_sql.py`: dynamic Text-to-SQL with a scripted LLM (repairs, cost guard, bounded attempts, provenance, fallback, record sheet, distinct counts), validator v2, schema context, value linking.
* `eval/run_sql_eval.py` + `eval/sql_golden.json` (32 unseen questions, execution accuracy) · `eval/run_routing_natural.py` + `eval/routing_natural.json` (38 ID-free questions) · `eval/smoke_test.py` (pre-demo check, `--llm` for live).
* `tests/test_pipeline_db.py`: DB-level write and schema blocking, exact balance vs ground truth, refund citation, hybrid evidence, abstention, graph multi-hop, full trace.
* `tests/test_retrieval_hybrid.py`: RRF math and ordering, gold document in the top 3 for dense/keyword/hybrid, metadata filter, no duplicate chunks, **record belongs to the asked student (4 IDs)**, unknown ID abstains, zero balance reported, hybrid evidence has the correct record + policy criteria, graph gating, unsupported abstains, offline answer format, explicit overdue field, every active student has enrolments.
* `eval/run_eval.py` + `eval/golden_set.json` (37 questions): routing accuracy and confusion; Recall@5/MRR for dense vs keyword vs hybrid; exact-match vs ground-truth SQL; expected facts; abstention; grounding; eligibility verdicts (LLM mode); `--only H` limits LLM usage.

---

## 4. Frontend (`frontend/src/`)

```
main.tsx
 └─ App.tsx                     state: turns[], input, health, docs, forceOffline, sidebar, progress
     ├─ Sidebar.tsx             collapsible; recent conversations (read-only history, history.ts / localStorage); knowledge base + PDF upload
     ├─ StatusBar.tsx           3 plain indicators from /api/health: database · search index · "AI assistant on" (toggle offline); no model names
     ├─ theme.ts                light/dark theme (class on <html>, saved in localStorage; palette remapped in index.css)
     ├─ Welcome (in App.tsx)    heading + 3 example groups (shown when there are no turns)
     └─ AnswerCard.tsx          one per answered turn: route label, verification badge, markdown answer,
          │                     citation chips, cited-sources row, "View how this answer was generated"
          └─ Inspector.tsx      plain-language tabs over THIS response: Overview (source match bars, what was noticed in the
                                question, closest known question type, checks), Database (AI-written SQL, resolved values,
                                assumptions, attempts, rows; complete student record), Documents (passages, matched by
                                meaning / keywords), Graph, Steps (plain step names + timings)
```
* **API communication:** `api.ts` wraps `fetch` for `/api/health`, `/api/documents`, `/api/ask`, `/api/documents/upload`. Errors surface the backend `detail`. Vite proxies `/api` to `:8000`, so there's no CORS and no hard-coded host.
* **State:** local React state only. A turn holds its own `response`, and **each AnswerCard owns its inspector**. Earlier versions bound a single side panel to a separately tracked `selected` turn, which could show a previous answer's evidence next to a new question (the HU2024-0057 mismatch reported in the audit).
* **Rendering:** `react-markdown` + `remark-gfm` (tables). Citation markers are rewritten into `#cite-…` links and rendered as buttons. `ui.tsx` holds plain-language labels (route → "Student records" / "University documents" / "Records + policy" / "Not supported"; SQL intent → "Fee account", …).

---

## 5. Where each suggested technology lives
| Technology | File(s) | Real use |
|---|---|---|
| Text-to-SQL | `structured/text_to_sql.py`, `schema_context.py`, `value_linking.py`, `glossary.py`, `validator.py`, `db/views.sql` | Dynamic LLM SQL (primary with an LLM): schema context + value linking + JSON plan + validation + cost guard + bounded repair; templates offline / fallback |
| Hybrid search + RRF | `retrieval/hybrid.py` | pgvector + Postgres FTS, `rrf_fuse` |
| Metadata filtering | `retrieval/hybrid.py:_where` | doc_type (research intent), MCP `search_documents(doc_type)` |
| Tabular RAG / table-to-text | `ingestion/chunker.py`, `structured/service.py:table_to_text`, `schema_mapping.py` | PDF tables, SQL results, entity cards |
| Semantic router | `routing/router.py` | Exemplar embeddings + signals |
| Self-RAG (inspired) | `pipeline/graph.py:grade` | Critic → retry/abstain, bounded |
| HyDE | `pipeline/graph.py:unstructured` | First retry strategy when an LLM is present |
| Graph RAG | `graph_kg/knowledge_graph.py` | 2-hop relationship facts |
| LangChain / LangGraph | `llm/provider.py`, `pipeline/graph.py` | Chat models + fallbacks; state machine |
| MCP | `app/mcp_server.py` | 3 read-only tools |
