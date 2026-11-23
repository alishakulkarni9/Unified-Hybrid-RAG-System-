# Project Status

_Last updated: 2026-11-23 — end-to-end build complete (M1–M8)_

## Current state
**Working end-to-end system, verified.** 60/60 tests pass. Offline evaluation: routing 94.6%, structured
exact-match 100%, Recall@5 1.0, abstention 100%, grounded 100%. LLM mode (Groq gpt-oss-120b) verified with spot checks
through the UI proxy.

| # | Milestone | Status |
|---|---|---|
| M0 | Planning, docs foundation | ✅ |
| M1 | Schema, read-only role, seeded data (300 students), generated PDFs (7) | ✅ |
| M2 | Ingestion (PyMuPDF, tables, entity cards, schema catalogue) + hybrid retrieval | ✅ |
| M3 | Templates, schema-linked LLM Text-to-SQL, sqlglot validator, read-only executor | ✅ |
| M4 | LLM layer, router + safety guard, LangGraph pipeline, grounding, citations, API | ✅ |
| M5 | React UI (chat, evidence, trace, upload, offline toggle) | ✅ (builds; API verified via the proxy; visual check in a browser pending by the user) |
| M6 | Self-RAG grading, bounded retries, HyDE | ✅ |
| M7 | Evaluation harness + golden set | ✅ |
| M8 | MCP server (3 tools), knowledge graph | ✅ |
| M9 | Docs, demo guide | ✅ docs updated. **Pending: user visual review, demo video, PPT** |

## Blockers / user actions
1. **Git history is unrelated to GitHub** (local `main` was created without the remote commit). Fix in "Git" below before pushing.
2. Set `LLM_PROVIDER=groq` in `.env` (currently `mock`). Add `GEMINI_API_KEY` optionally (automatic fallback).
3. Rename `LLM_API_KEY` to `GROQ_API_KEY` in `.env` (the old name still works).

## Git (the user runs these; Claude never does)
```powershell
# local main has no common history with origin/main (which holds only README.md and .gitignore)
Move-Item README.md, .gitignore ..\          # temporarily move local versions (they already contain the remote content + additions)
git rebase origin/main                       # replays the local docs commit on top of GitHub's initial commit
Move-Item -Force ..\README.md, ..\.gitignore .
git branch --set-upstream-to=origin/main main
git status                                   # .env must NOT appear
```

## Exact next steps
1. The user opens the UI and reviews the visual polish. Report anything to adjust.
2. Optional: run `eval.run_eval --provider groq` once for LLM-mode numbers (rate limits permitting).
3. Record the demo following `docs/DEMO_GUIDE.md`. Build the PPT from README key results + ARCHITECTURE + DECISIONS.
