# CLAUDE.md — persistent rules for Claude Code sessions

Project: **Unified Hybrid RAG** — University Intelligence Assistant over structured (Postgres) + unstructured (PDF) data for a fictional university ("Halvorsen University").
Deadline-critical internship submission. Read `docs/PROJECT_STATUS.md` first every session — it holds the current milestone and exact next steps.

## Git — STRICT
- NEVER run: git add / commit / push / pull / merge / rebase / reset / checkout / init / remote / config, or anything that changes history or config.
- Allowed (read-only): git status, git diff, git log, git remote -v, git branch.
- At the end of every milestone (and any stable point), REMIND the user to commit: list the files to stage and give a suggested commit message. The user commits manually.
- Never create or commit secrets. Only `.env.example` is tracked; `.env` is gitignored.

## Workflow
- Work one milestone at a time; stop for user approval at architectural checkpoints.
- Focused, modular changes. Don't regenerate working files. Don't re-scan the whole repo — use docs/ for context.
- Verify before claiming anything works (run the relevant pytest / script). Report: changed files, test results, next steps — concisely.
- After each milestone update: `docs/PROJECT_STATUS.md` (always), `docs/TESTING.md`, `README.md`, and `docs/PROMPT_LOG.md` (real prompts only, never fabricated).
- Record new tech choices/trade-offs in `docs/DECISIONS.md`.
- Avoid new dependencies unless there is a concrete reason; note it in DECISIONS.md.

## Engineering invariants
- LLM access only via `backend/app/llm/` provider interface. `LLM_PROVIDER=mock` must always work offline and deterministically (tests use it).
- SQL: SELECT-only, sqlglot-validated, table allowlist, LIMIT enforced, executed with a read-only DB role + `READ ONLY` transaction + statement_timeout.
- Numeric facts in answers must come from executed SQL results (grounding check enforces this).
- Every answer carries citations (doc + page/chunk, or SQL query + table). Insufficient evidence → abstain, don't guess.
- Data generation is seeded and reproducible (`SEED` in config).

## Stack (locked — see docs/DECISIONS.md)
Neon Postgres16+pgvector · psycopg3 · FastAPI · LangGraph + LangChain chat models (Groq primary, Gemini fallback, Mock default) · sentence-transformers bge-small-en-v1.5 · sqlglot · PyMuPDF · networkx · mcp SDK · React+TS+Vite+Tailwind v4 · pytest.
Use **Python 3.12** (`python`, not `py` which is 3.14). Pin dependency versions.

## Layout (planned)
`backend/app/{api,llm,ingestion,retrieval,structured,routing,pipeline,graph}` · `backend/data_gen` · `backend/db` · `backend/tests` · `backend/eval` · `frontend/` (React+TS+Vite) · `docs/`

## Commands
See `README.md` → Setup / Run / Test (kept current).
