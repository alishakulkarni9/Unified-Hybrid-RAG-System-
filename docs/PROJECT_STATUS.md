# Project Status

_Last updated: 2026-11-23: audit, correctness fixes and UI redesign complete_

## Current state
Working end to end and verified: **91/91 tests**. Offline evaluation: routing 94.6%, structured exact-match 100%, Recall@5 1.0 (hybrid),
abstention 100%, grounded 100%. **LLM mode (hybrid subset): eligibility verdicts 4/4, calculations/facts 3/3, grounded 7/7.**
Frontend rebuilt as "University Intelligence Assistant" (strict TS build passes; served and API-verified through the Vite proxy).

## This round
| Phase | Status |
|---|---|
| 1. Codebase walkthrough (`docs/CODEBASE_WALKTHROUGH.md`) | ✅ |
| 2. Retrieval / Text-to-SQL / hybrid audit | ✅ 9 findings fixed (see TESTING.md, A1–A9) |
| 3. Evaluation | ✅ +31 tests, verdict metric, `--only` subset, N/A for unmeasured metrics |
| 4. Frontend redesign | ✅ (visual review in a real browser by the user still pending) |
| 5. Constraints | ✅ no endpoint removed, API changes additive, `.env` untouched, no git writes |
| 6. Verification | ✅ backend tests, frontend build, eval, live API checks of structured / unstructured / hybrid |

## Not verified by Claude
* **Browser console and visual layout.** No browser automation was available in this session. Vite served every module (HTTP 200) and the API
  returned the expected data, but the user should open http://localhost:5173 and check the console once.

## Blockers / user actions
1. Git history: if not yet done, follow the rebase steps from the previous handoff before pushing.
2. `.env`: `LLM_PROVIDER=groq` for LLM mode (the server falls back to offline mode if the key is missing).

## Exact next steps
1. User visual review of the UI. Collect any layout tweaks.
2. Record the demo video (`docs/DEMO_GUIDE.md`).
3. Optional improvements (prioritised in the handoff): deterministic name→ID resolution, department filter inference, BM25 via a ranking function, near-duplicate removal.
