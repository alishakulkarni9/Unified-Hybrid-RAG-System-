# Project Status

_Last updated: 2026-11-23: Milestone B (dynamic Text-to-SQL) implemented; awaiting user review_

## Current state
Working end to end. **129/129 tests** (91 previous + 38 new Text-to-SQL tests). The frozen unstructured pipeline is unchanged:
the offline evaluation is identical before and after Milestone B (routing 94.6%, Recall@5 dense/keyword/hybrid 1.00/0.94/1.00,
MRR 0.931/0.853/0.926, structured exact-match, abstention and grounding 100%).

## Upgrade plan (P6/P7)
| Milestone | Scope | Status |
|---|---|---|
| B. Dynamic Text-to-SQL | schema context, value linking, glossary + governed views, JSON plan, validator v2, cost guard, bounded repair, templates demoted, inspector shows attempts/assumptions | ✅ implemented, **waiting for user review** (results in TESTING.md) |
| C. Graph RAG (structured entities only) | edge provenance, name/topic seeding, path retrieval, Graph tab | next, after approval |
| D. Hybrid orchestration | SQL + documents (+ graph when relevant) | partially done in B (hybrid context, D43); verification pending |
| E. Frontend + eval + docs | light/dark theme (persisted), remove "Sample data is fictional", inspector review, full regression, README/DEMO docs | ✅ theme + footer + inspector + smoke test (`eval/smoke_test.py`, 8/8 live) + long-list answer fix; README pending |

## Demo-ready state (2026-11-24, 01:00)
* `.env`: `GROQ_MODEL=openai/gpt-oss-20b` (120b daily quota exhausted) + `GEMINI_API_KEY` (fallback, verified).
* Smoke test with the LLM: **8/8** (both demo questions correct, grounded, LLM-written SQL).
* 129/129 tests, frontend build passes.
* Final Text-to-SQL evaluation (2 runs) not completed: stopped by the Groq daily quota. Completed measurement:
  run 1 (gpt-oss-120b), legacy pipeline 24/32 vs new 31/32 on strict scoring (the 1 miss returned the correct students,
  one row per course).

**Frozen (not modified):** `ingestion/*` (incl. `schema_mapping.py`), `retrieval/hybrid.py`, `embeddings.py`, `data_gen/documents.py`,
the `unstructured` node, document grading heuristics, `GRADE_SYSTEM`/`HYDE_SYSTEM`/`ANSWER_SYSTEM`, document citations.
**Shared files changed (minimal, additive):** `pipeline/graph.py` (structured node passes `hybrid`; SQL `sql_ok`/evidence/response
accept a validated LLM query with 0 rows; additive SQL provenance fields), `api/main.py` (warm-up of the new caches),
`data_gen/generate_all.py` (applies `db/views.sql`).

## User actions
1. Review Milestone B (questions to try: see DEMO_GUIDE.md "Text-to-SQL").
2. New views already applied to Neon. On a fresh database `generate_all` applies them; on an existing one: `python -m data_gen.apply_views`.
3. Commit (files listed in the handoff).

## Known risks
* Groq free tier: 8,000 tokens/minute. Back-to-back hybrid questions are throttled; on a provider error the structured path
  falls back to templates (labelled) and the answer falls back to quoted evidence.
