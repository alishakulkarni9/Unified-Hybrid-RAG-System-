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
| D7 | LLM interface | **LangChain chat models**: `ChatGroq` (primary: lowest latency, best for the demo video), `ChatGoogleGenerativeAI` (fallback), plus our own deterministic **MockChatModel** | Provider switch through `LLM_PROVIDER`. The mock keeps development and tests offline. | Free-tier rate limits. Mitigation: at most ~3 LLM calls per question, and cheap heuristic grading before any LLM grading. |
| D8 | Text-to-SQL | **Schema linking + templates + LLM generation**, all passing our own **sqlglot validator** and executed with a **read-only role**, READ ONLY transaction and statement_timeout | Templates guarantee exact numbers for common intents. The LLM handles the long tail. LangChain's `SQLDatabaseChain` is not used because it bypasses the safety layer. | Templates cover fewer phrasings. |
| D9 | Router | **Our own semantic router**: exemplar-embedding similarity + deterministic signals (ID regex, aggregation words), with "close margin → HYBRID" | Fast (no LLM call), testable, and needs HYBRID detection, which the `semantic-router` library does not handle cleanly. | Needs ~15 exemplars per route. |
| D10 | Schema mapping | (a) Embedded table and column descriptions for schema linking. (b) **Table-to-text entity cards** (courses, scholarships, departments, programmes) with `source_table`/`pk` metadata. (c) PDF tables turned into row-level text | Directly addresses the "Schema Mapping" evaluation criterion. Connects vector hits to exact SQL rows. | Extra ingestion step (small). |
| D11 | Self-RAG | Evidence grader node; **at most 2 retries** (rewrite, then HyDE), then abstain | Explicit failure handling, bounded latency. | "Self-RAG-inspired": no reflection-token fine-tuning. |
| D12 | HyDE | Only triggered when fused retrieval confidence is below the threshold | Helps vague queries without drift on precise ones. | Threshold tuned on the eval set. |
| D13 | Graph RAG (Tier 2) | `kg.nodes`/`kg.edges` in Postgres + **networkx** traversal for multi-hop questions | Named by the company. Pure-Python, so it adds no infrastructure. | Limited compared with Neo4j; enough at this scale. |
| D14 | MCP (Tier 2) | Official **`mcp` Python SDK (FastMCP)**, read-only tools; demonstrated with MCP Inspector or Claude Desktop | Named by the company ("enterprise data connectors"). Reuses the service layer. | – |
| D15 | Parsing | **PyMuPDF** (text by page + `find_tables`) | Fast, wheels available, no external services. | – |
| D16 | DB driver | **psycopg 3 (binary)** + `pgvector` Python adapter, no ORM | Fewer layers. Raw SQL is needed anyway for FTS and vector queries. | – |
| D17 | Frontend | **React + TypeScript + Vite + Tailwind CSS v4** | Polished UI quickly, no heavy component library. | – |
| D18 | Synthetic data | Seeded **Faker**; PDFs generated with PyMuPDF | Reproducible (`SEED`), no reportlab. | Simpler layouts than real PDFs. |
| D19 | Testing/eval | **Pytest** + our own metrics (routing accuracy, Recall@k, MRR, numeric exact-match, abstention accuracy) | Deterministic, needs no LLM judge. | RAGAS omitted (needs an LLM judge, adds cost). |
| D20 | Python runtime | **Python 3.12** venv (`python -m venv .venv`; NOT `py`, which defaults to 3.14) | torch and other wheels are reliable on 3.12. | – |

## Considered and rejected
- **ChromaDB**: not named by the company. No real keyword/hybrid search. Basic metadata filters with no joins to relational data. Would split data across two stores and weaken joint queries.
- **Qdrant**: named and strong, but would add a second store alongside Postgres. Kept as a fallback only if Postgres hosting fails.
- **Pinecone**: cloud-only, no benefit over pgvector here.
- **LlamaIndex**: overlaps with LangChain/LangGraph; two frameworks would add complexity.
- **Docker Desktop**: needs WSL2, a large install and possibly a reboot. Too risky for the deadline.
- **Neo4j**: too much infrastructure for a lightweight graph.
- **Cross-encoder reranker, RAGAS, LLM router tie-breaker**: Tier 3, only if time remains.
