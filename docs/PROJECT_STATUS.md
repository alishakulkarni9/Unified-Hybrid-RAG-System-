# Project Status

_Last updated: 2026-11-23 — Milestone 0 (Planning & foundation)_

## Current milestone
**M0 — Planning & documentation foundation: DONE.** Awaiting user approval of architecture (see "Open decisions").

## Completed
- Workspace inspected. `e:\dell_project` was empty and **not a git repository**. README.md/.gitignore exist only on GitHub.
- Toolchain checked: Python 3.12.10 ✅, Node 22.17 / npm 10.9 ✅, Git 2.53 ✅, Docker ❌, PostgreSQL/psql ❌, GPU ❌.
- Created: `CLAUDE.md`, `docs/{PROJECT_STATUS,ARCHITECTURE,DECISIONS,PROMPT_LOG,TESTING,DEMO_GUIDE}.md`, `.env.example`.
- Deliberately NOT created locally: `README.md`, `.gitignore`. They would conflict with the GitHub versions when the repo is connected. They will be extended after the connection.

## Decisions — RESOLVED (2026-11-23)
Stack locked in `docs/DECISIONS.md` (D1–D20): Neon Postgres+pgvector, LangGraph orchestration, Groq primary LLM / Gemini fallback / Mock default. Tier 2 now includes Graph RAG + MCP.

## Blockers (user actions before M1)
1. Connect the local folder to GitHub (commands below), then commit the M0 docs.
2. Create a Neon project (free): enable pgvector, put the connection string in a local `.env` (never committed).
3. (Optional now, needed by M9) Groq API key → `.env`.

## Connecting this folder to GitHub (user runs these; Claude must not)
```powershell
cd e:\dell_project
git init
git remote add origin <your-repo-url>
git fetch origin
git checkout -b main --track origin/main   # use 'master' if that is the default branch
```
These steps work because the new local files (CLAUDE.md, docs/, .env.example) don't clash with README.md/.gitignore on the remote.

## Milestone roadmap (≈15 h budget)
| # | Milestone | Tier | Est. | Status |
|---|---|---|---|---|
| M0 | Planning, docs foundation | – | 0.5h | ✅ |
| M1 | Backend scaffold, DB schema + roles, seeded structured data, generated PDFs | 1 | 1.5h | ⏳ |
| M2 | Ingestion (PyMuPDF, chunking, tables) + dense/FTS/RRF hybrid retrieval | 1 | 2h | |
| M3 | Structured path: schema catalog, templates, LLM Text-to-SQL, validator, RO executor, table-to-text | 1 | 2h | |
| M4 | LLM layer (mock + OpenAI-compatible), router, orchestrator, grounded generation, citations, abstention, `/api/ask` | 1 | 2h | |
| ★ | **Checkpoint: end-to-end backend demo works offline (mock)** | | | |
| M5 | Frontend: chat, citations, SQL/table view, reasoning trace, ingest page | 1 | 2.5h | |
| M6 | Self-RAG grader + bounded retries + conditional HyDE | 2 | 1.5h | |
| M7 | Evaluation harness (golden set, routing acc, Recall@k/MRR ablation, answer accuracy, abstention) | 2 | 1h | |
| M8 | MCP server; lightweight knowledge graph (Graph RAG) | 2 | 1.5h | |
| M9 | Real LLM provider hook-up, docs polish, demo script, PPT material | – | 1h | |

## Exact next steps
1. User: answer the open decisions and connect the repo.
2. Claude: start M1. Create `backend/` (pyproject/requirements), `backend/db/schema.sql` + `roles.sql`, `backend/data_gen/`, and extend `.gitignore` + README.
