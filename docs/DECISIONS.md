# Technology Decisions & Trade-offs

All decisions below were **APPROVED by the user on 2026-11-23** (prompts P2/P3). Guiding rule: favour the technologies the company names, **but only libraries that install cleanly on Windows/Python 3.12 and are mature enough to integrate without surprises within a ~15 h deadline.**

## Locked stack

| # | Layer | Decision | Rationale | Trade-off / mitigation |
|---|---|---|---|---|
| D1 | Relational + vector store | **PostgreSQL 16 + pgvector (HNSW)**, one database | Joint queries: relational filters, vector similarity and full-text search in one SQL statement. pgvector is named by the company. Supports the "orchestrate a joint query" criterion. | – |
| D2 | DB hosting | **Neon free tier** (managed Postgres; `CREATE EXTENSION vector`) | Dev machine has no Docker or Postgres. Neon gives a single IPv4 connection string, nothing to install, and is ready in about 5 min. Code only reads `DATABASE_URL_*`, so Docker could be swapped in later with no code changes. | Network dependency; idle compute auto-suspends (~1 s cold start). Mitigation: warm-up call on API startup; pick the region nearest the user. |
| D3 | Keyword search | **Postgres full-text search** (`tsvector`, `ts_rank_cd`, GIN index) | Persistent, same metadata filters, no extra dependency. | Not strict BM25. Called "keyword/FTS" honestly. |
| D4 | Fusion | **Reciprocal Rank Fusion (k=60)** | No dependence on score scales, no tuning. | Ignores score magnitude. |
| D5 | Embeddings | **`BAAI/bge-small-en-v1.5`** via sentence-transformers (CPU, 384-d) | Good retrieval quality for its size, no GPU required. | ~250 MB one-time download (torch CPU). |
| D6 | Orchestration | **LangGraph** state graph: route → retrieve → grade → (retry/HyDE) → generate → verify | Named by the company (LangChain ecosystem). The Self-RAG loop maps directly onto graph edges. The graph diagram can be exported for the PPT. Mature 1.x API. | Framework dependency; versions pinned in requirements. |
| D7 | LLM interface | **LangChain chat models**: `ChatGroq` with **`openai/gpt-oss-120b`**, reasoning_effort=low (primary; `llama-3.3-70b-versatile` was retired: 404 on 2026-11-23), `ChatGoogleGenerativeAI` (fallback), plus our own deterministic **MockChatModel** | Provider switch through `LLM_PROVIDER`. The mock keeps development and tests offline. | Free-tier rate limits. Mitigation: at most ~3 LLM calls per question, and cheap heuristic grading before any LLM grading. |
| D8 | Text-to-SQL | **Schema linking + templates + LLM generation**, all passing our own **sqlglot validator** and executed with a **read-only role**, READ ONLY transaction and statement_timeout | Templates guarantee exact numbers for common intents. The LLM handles the long tail. LangChain's `SQLDatabaseChain` is not used because it bypasses the safety layer. | Templates cover fewer phrasings. |
| D9 | Router | **Our own semantic router**: exemplar-embedding similarity + deterministic signals (ID regex, aggregation words), with "close margin → HYBRID" | Fast (no LLM call), testable, and needs HYBRID detection, which the `semantic-router` library does not handle cleanly. | Needs ~15 exemplars per route. |
| D10 | Schema mapping | (a) Embedded table and column descriptions for schema linking. (b) **Table-to-text entity cards** (courses, scholarships, departments, programmes) with `source_table`/`pk` metadata. (c) PDF tables turned into row-level text | Directly addresses the "Schema Mapping" evaluation criterion. Connects vector hits to exact SQL rows. | Extra ingestion step (small). |
| D11 | Self-RAG | Evidence grader node; **at most 2 retries** (rewrite, then HyDE), then abstain | Explicit failure handling, bounded latency. | "Self-RAG-inspired": no reflection-token fine-tuning. |
| D12 | HyDE | Only triggered when fused retrieval confidence is below the threshold | Helps vague queries without drift on precise ones. | Threshold tuned on the eval set. |
| D13 | Graph RAG (Tier 2) | **networkx graph built in memory at startup** from `uni.*` + document metadata (CHANGED: no kg tables needed; always consistent with the source) for multi-hop questions | Named by the company. Pure-Python, so it adds no infrastructure. | Limited compared with Neo4j; enough at this scale. |
| D14 | MCP (Tier 2) | Official **`mcp` Python SDK v2 (`MCPServer`; FastMCP was renamed in v2)**, read-only tools; demonstrated with MCP Inspector or Claude Desktop | Named by the company ("enterprise data connectors"). Reuses the service layer. | – |
| D15 | Parsing | **PyMuPDF** (text by page + `find_tables`) | Fast, wheels available, no external services. | – |
| D16 | DB driver | **psycopg 3 (binary)** + `pgvector` Python adapter, no ORM | Fewer layers. Raw SQL is needed anyway for FTS and vector queries. | – |
| D17 | Frontend | **React + TypeScript + Vite + Tailwind CSS v4** | Polished UI quickly, no heavy component library. | – |
| D18 | Synthetic data | Seeded **Faker**; PDFs generated with PyMuPDF | Reproducible (`SEED`), no reportlab. | Simpler layouts than real PDFs. |
| D19 | Testing/eval | **Pytest** + our own metrics (routing accuracy, Recall@k, MRR, numeric exact-match, abstention accuracy) | Deterministic, needs no LLM judge. | RAGAS omitted (needs an LLM judge, adds cost). |
| D20 | Python runtime | **Python 3.12** venv (`python -m venv .venv`; NOT `py`, which defaults to 3.14) | torch and other wheels are reliable on 3.12. | – |

## Added during implementation
| # | Decision | Rationale |
|---|---|---|
| D21 | **Single DB credential + `SET LOCAL ROLE app_reader`** instead of a second login role | Neon pooled endpoint; no extra secret. Role switch is transaction-scoped. The validator forbids `SET`/`RESET`, so a query cannot escape the role. |
| D22 | **Templates for entity intents; LLM-first for open aggregates; templates as fallback** | Exact numbers for the most common questions, LLM flexibility for the long tail, deterministic offline behaviour. |
| D23 | **Safety guard in the router** (DML / prompt-injection patterns → abstain before retrieval) | Cheaper and clearer than relying only on downstream validation. The validator still covers LLM-generated SQL. |
| D24 | **Hybrid route requires an entity identifier** | Generic policy questions were over-routed to hybrid (wasted SQL). Routing accuracy rose from 85.7% to 94.6%. |
| D25 | **Numeric grounding with derivation check** | Allows transparent calculations (4,900 × 75% = 3,675) while flagging invented figures. |
| D26 | **Table cells rebuilt from glyph positions** | `find_tables().extract()` scrambled punctuation (`$1450000 , .`); reading per-cell glyphs fixed it. |
| D27 | **Fail-soft LLM**: every LLM call has a deterministic fallback | A provider outage or rate limit never breaks a demo. |

## Added during the audit (2026-11-23)
| # | Decision | Rationale |
|---|---|---|
| D28 | **Evidence inspector per answer** (no global side panel) | A global panel tied to a "selected" turn displayed stale evidence next to new questions (audit A1) |
| D29 | **Explicit derived facts in SQL** (`overdue_balance`, `days_overdue`, `as_of_date`) + today's date in the prompt | The LLM must not infer temporal conditions; a 69-days-overdue balance was judged "not overdue" (A2) |
| D30 | **Full schema in Text-to-SQL prompts, ordered by schema linking** | With 10 tables, dropping tables caused a wrong answer (A4); ordering keeps the linking signal |
| D31 | **Entity resolution before retrieval**; unknown student → abstain | Prevents answering about a non-existent record from unrelated documents (A6) |
| D32 | **Record guard** for student-filtered queries | Defence in depth against LLM SQL returning another student's rows |
| D33 | **Offline critic needs strong lexical support** (≥ 30% of best FTS score) + domain stop-words | Single-term / stem-collision matches were accepted as evidence (A8) |
| D34 | **Isolated RNG (`rng2`) for data additions** | Fixes data gaps without changing any previously seeded value used in docs/tests |
| D35 | **Dataset institution name kept; product rebranded** | The UI, API title, MCP name and prompts say "University Intelligence Assistant". Regenerating the fictional documents and scholarship names ("Halvorsen Access Grant") would change tested data for no functional gain. |

## Considered and rejected
- **ChromaDB**: not named by the company. No real keyword/hybrid search. Basic metadata filters with no joins to relational data. Would split data across two stores and weaken joint queries.
- **Qdrant**: named and strong, but would add a second store alongside Postgres. Kept as a fallback only if Postgres hosting fails.
- **Pinecone**: cloud-only, no benefit over pgvector here.
- **LlamaIndex**: overlaps with LangChain/LangGraph; two frameworks would add complexity.
- **Docker Desktop**: needs WSL2, a large install and possibly a reboot. Too risky for the deadline.
- **Neo4j**: too much infrastructure for a lightweight graph.
- **Cross-encoder reranker, RAGAS, LLM router tie-breaker**: Tier 3, only if time remains.
