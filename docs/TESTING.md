# Testing & Evaluation

## Commands
```powershell
cd backend
..\.venv\Scripts\python -m pytest                          # all tests (DB tests are skipped if DATABASE_URL_ADMIN is unset)
..\.venv\Scripts\python -m eval.run_eval --provider mock   # offline metrics -> eval/results/latest_mock.json
..\.venv\Scripts\python -m eval.run_eval --provider groq   # LLM mode (≈3 LLM calls/question; mind free-tier rate limits)
```

## Test suite: 60 passed (2026-11-23, 24 s)
| File | Covers |
|---|---|
| `test_sql_safety.py` (37) | 24 unsafe statements rejected (DROP/DELETE/UPDATE/INSERT, stacked statements, DML inside a CTE, SELECT INTO, pg_catalog / information_schema / rag schema, pg_sleep, pg_read_file, current_setting, set_config, dblink, COPY, GRANT, TRUNCATE, ALTER, SET ROLE, FOR UPDATE, empty). LIMIT injection and clamping. CTEs and joins allowed. **Every template passes the validator.** |
| `test_units.py` (8) | Grounding (exact, derived, invented, IDs ignored), citation normalisation, SQL and PDF table-to-text, entity extraction, template matching priority |
| `test_router.py` (4) | Routing accuracy ≥ 85% on 19 held-out questions. Safety guard blocks DML, injection and credential requests before retrieval. |
| `test_pipeline_db.py` (11) | DB layer blocks writes and the `rag` schema under `app_reader`. Exact balance equals ground-truth SQL (1325.00). Refund answer cites the policy table. Hybrid combines SQL and policy. Out-of-scope abstains with no sources. Research filter + graph multi-hop. Every pipeline stage appears in the trace. |

## Evaluation: `eval/golden_set.json` (37 questions)
Offline/deterministic mode (`--provider mock`), 2026-11-23:

| Metric | Value |
|---|---|
| Routing accuracy | **94.6%** (35/37), median 17 ms |
| Confusion | structured 10/10 · unstructured 14/17 (3 → structured; 1 accepted as alt route) · hybrid 6/6 · out_of_scope 4/4 |
| Retrieval Recall@5 / MRR: dense | 1.000 / 0.931 |
| Retrieval Recall@5 / MRR: keyword (FTS) | 0.941 / 0.882 |
| Retrieval Recall@5 / MRR: hybrid (RRF) | 1.000 / 0.926 |
| Structured exact-match vs ground-truth SQL | **100%** |
| Expected fact present | **100%** |
| Abstention accuracy | **100%** |
| Grounded answers | **100%** |
| Median end-to-end latency (offline) | 0.93 s |

**Reading the ablation honestly:** on this small, clean corpus, dense retrieval alone is already strong. Hybrid RRF
matches its recall, with a 0.005 lower MRR. Keyword search gives exact-token robustness (policy codes such as
`FIN-04`, course codes, figures), and RRF keeps recall at 1.0 when either leg misses.

**LLM-mode spot checks** (Groq gpt-oss-120b, manual, 2026-11-23): scholarship eligibility (hybrid, correct "not
eligible — overdue $1,325.00"), Access Grant eligibility (correct, criteria table), week-2 refund
($4,900.00 × 75% = $3,675.00, derived figure verified), department with highest attendance (LLM SQL validated,
EEE 85.95%), and BUS students with >3 courses (LLM SQL, 57). All were grounded with valid citations.

## Bugs found and fixed during testing
| Issue | Fix |
|---|---|
| PDF headings were merged into body blocks, so the whole document became one section | Line-level font-size segmentation |
| Ligatures (`ﬁ`) broke keyword search | NFKC normalisation |
| Table cells were scrambled (`$1450000 , .`, `089 .`) | Per-cell glyph reconstruction |
| Groq `llama-3.3-70b-versatile` retired (404) | Switched to `openai/gpt-oss-120b`; LLM calls made fail-soft |
| LLM grader rejected policy passages for student-specific questions | Clarified the grader prompt + a high-similarity veto guard |
| gpt-oss cites as `【S1】` | Answer normalisation |
| Refund used multi-term tuition | Fee template exposes `current_term_tuition` / `current_term_balance` |
| Aggregate template mis-fired ("highest attendance by dept") | LLM-first for open aggregates; templates as fallback |
| Generic policy questions over-routed to hybrid | Hybrid requires an entity identifier (85.7% → 94.6%) |
| Regex `\b` written as a backspace character by a patch script | Fixed and scanned all sources for control characters |

## Known limitations
- Routing misses: re-mark fee (U05) and payment due date (U16) route to structured. The pipeline still answers
  correctly via the structured → documents fallback (one extra hop).
- The heuristic critic (offline mode) is more permissive than the LLM critic, so offline answers may include an extra context passage.
- Grounding checks numbers, not dates written in words or every qualitative claim.
- Evaluation metrics were computed in offline mode. The LLM path was verified by spot checks, to stay within free-tier rate limits.
