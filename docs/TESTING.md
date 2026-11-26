# Testing & Evaluation

## Commands
```powershell
cd backend
..\.venv\Scripts\python -m pytest                                    # 145 tests (DB tests skip if DATABASE_URL_ADMIN is unset)
..\.venv\Scripts\python -m eval.run_eval --provider mock             # full golden set, offline -> eval/results/latest_mock.json
..\.venv\Scripts\python -m eval.run_eval --provider groq --only H    # hybrid subset with the LLM (≈3 calls/question)
..\.venv\Scripts\python -m eval.run_sql_eval --provider groq --runs 2  # Text-to-SQL execution accuracy, 32 unseen questions
cd ..\frontend; npm run build                                        # strict TypeScript check + production build
```

## Text-to-SQL: unseen questions, execution accuracy (2026-11-23)
`eval/sql_golden.json`: 32 questions not covered by any template or example (filters, joins, GROUP BY/HAVING, rankings with
ties, comparisons via subquery, name resolution, empty results, one question the schema cannot answer). Ground-truth SQL written
independently; a prediction is correct when its result set matches (extra columns allowed).

| Pipeline (gpt-oss-120b, 1 run) | Correct |
|---|---|
| Previous template-first pipeline | **24 / 32** (templates intercepted 5 questions, ties dropped by LIMIT 1, invented a NULL salary column) |
| Dynamic Text-to-SQL | **31 / 32** (the miss returned the right students, one row per course; later fixed in scoring) |

A second run was stopped by the Groq daily token quota (200k/day), so run-to-run variance is not measured. Spot checks on
`openai/gpt-oss-20b`: smoke test 8/8, an unseen faculty/enrolment question matched ground truth (14 faculty) after fixing a
row-vs-entity counting bug (regression tests added).

## Natural-language question intake (2026-11-24)
`python -m eval.run_routing_natural` (no LLM): 38 student-style questions without IDs (self-described students, students
named instead of IDs, "my …" requests, policy, records, out-of-scope). **Before 28/38 (73.7%) → after 37/38 (97.4%)**;
"ask for the student ID" detected 3/3. Original golden routing unchanged at 35/37 (94.6%). Remaining miss: N20
"How many credits can a student take in one term?" → structured (left as an honest miss; not tuned on the test set).
Live (gpt-oss-20b): self-described Merit question → hybrid, catalogue SQL + policy, criteria table; "Is Aarav Sharma
eligible…" → name resolved to HU2023-0142 → not eligible (overdue $1,325), 5 s.

**Typo tolerance (live finding, 2026-11-24):** "Is Aarav Sharma *eligive* for …" missed the policy signal, routed to the
database only, and the answer judged eligibility on CGPA alone (wrongly "eligible"). Policy keywords now match within a small
edit distance (`router.fuzzy_policy`); misspellings route to records + policy and the verdict is correct (not eligible, overdue).
Both routing sets unchanged (35/37, 37/38). Residual risk: a question whose policy intent is missed entirely can still be
answered from records alone.

## Test suite: 148 passed (2026-11-24, ~107 s)
New since the audit: `test_text_to_sql.py` (41), 13 natural-intake tests in `test_router.py`.
Latest addition: `test_hybrid_always_has_complete_record_even_if_llm_sql_is_partial` (regression for the live "cannot verify overdue"
answer). Live check on gpt-oss-20b: the Merit eligibility question answered **not eligible (overdue $1,325)** in 3/3 consecutive runs.

| File | Tests | Covers |
|---|---|---|
| `test_text_to_sql.py` (new) | 41 | Dynamic Text-to-SQL with a **scripted LLM** (deterministic, offline): join/aggregate first attempt; unknown column → precise validator feedback → repaired; DB error fed back; **cost guard** rejects a cartesian join; **attempts bounded** (3) and unsafe SQL never executed; empty result → model confirms / repairs with the right value; **provenance repair** adds the record key; "cannot answer" respected (no template guess); **LLM failure → template fallback** (balance 1325); comparison rows not trimmed by the record guard, single-record query trimmed; prompt contains schema, glossary and resolved values; hybrid context only on the hybrid route. Validator v2 rejects data-modifying CTE, stacked DROP, `rag` schema, pg_sleep, FOR UPDATE, misspelled column; accepts views, window functions, CTEs, subqueries. Schema context from the catalogue (FKs, values, join path through `enrolments`). Value linking for 6 entity types; duplicate name reported as ambiguous. |
| `test_sql_safety.py` | 37 | 24 unsafe statements rejected (DML/DDL, stacked statements, DML in CTE, SELECT INTO, system/rag schemas, pg_sleep, pg_read_file, current_setting, set_config, dblink, COPY, GRANT, TRUNCATE, ALTER, SET ROLE, FOR UPDATE, empty). LIMIT added/clamped. CTEs and joins allowed. Every template validates. |
| `test_units.py` | 8 | Grounding (exact, derived, invented, IDs ignored), citation normalisation, SQL and PDF table-to-text, entity extraction, template priority |
| `test_router.py` | 4 | Held-out routing ≥ 85%. Safety guard on DML / injection / credential requests. |
| `test_pipeline_db.py` | 11 | DB role blocks writes and the `rag` schema. Exact balance = ground truth. Refund cites the policy table. Hybrid combines SQL + policy. Abstention. Graph multi-hop. Full trace. |
| `test_retrieval_hybrid.py` | 31 | RRF formula and ordering. Gold document in the top 3 for **dense, keyword and hybrid** (4 queries × 3 modes). Keyword leg on exact terms. Metadata filter. No duplicate chunks. **Records belong to the asked student (4 IDs).** Unknown ID → abstain. Zero balance reported as $0.00. **Hybrid eligibility evidence has the correct record (CGPA 3.62, balance 1325) and the policy criteria (3.60, overdue)** and never mentions another student. Graph facts gated by relevance. Unsupported questions abstain. Offline answer format and mode. Explicit overdue fields. Every active student has current enrolments. |

## Evaluation results (executed 2026-11-23)
Golden set: `backend/eval/golden_set.json`, 37 questions (10 structured, 16 unstructured, 7 hybrid/graph, 4 out-of-scope).

**Offline mode (`--provider mock`, full set):**
| Metric | Value |
|---|---|
| Routing accuracy | **94.6%** (35/37), median 16–19 ms |
| Retrieval Recall@5 / MRR, dense | 1.000 / 0.931 |
| Retrieval Recall@5 / MRR, keyword (FTS) | 0.941 / 0.853 |
| Retrieval Recall@5 / MRR, hybrid (RRF) | 1.000 / 0.926 |
| Structured exact-match vs ground-truth SQL | **100%** (4/4) |
| Expected fact present | **100%** (excluding LLM-only calculations) |
| Abstention accuracy | **100%** |
| Grounded answers | **100%** |
| Eligibility verdicts | not measured: offline mode quotes evidence and does not judge |

**LLM mode (`--provider groq --only H`, Groq gpt-oss-120b):**
| Metric | Value |
|---|---|
| Eligibility verdict accuracy | **100%** (4/4: H01 not eligible (overdue), H02 yes, H04 yes, H05 yes) |
| Expected fact / calculation | **100%** (3/3: refund $3,675.00, late fee $75, DS510) |
| Grounded answers | **100%** (7/7) |
| Median latency | 11.1 s (H04 took 2 retries: 21 s) |

**Manual LLM-mode flexibility checks (2026-11-23):** lower-case/paraphrased ID question (correct verdict), email + enrolment
year (LLM SQL), credits by **name** "Aarav Sharma" (LLM SQL, 24 = ground truth), department with highest attendance (LLM SQL),
DS510 students below 75% (LLM SQL), highest-tuition programme (LLM SQL), unknown ID HU2099-9999 (abstains), blood type (says not recorded).

## Audit findings fixed in this round
| # | Finding | Type | Fix | Regression test |
|---|---|---|---|---|
| A1 | The UI evidence panel showed a *previous* answer's evidence (e.g. HU2024-0057 next to the HU2023-0142 question); the input placeholder suggested HU2024-0057 | UI state | Inspector attached to each answer; placeholder has no ID | build + `test_hybrid_eligibility…` (backend never mixes records) |
| A2 | LLM concluded "not overdue" for a balance 69 days past due (no date in context) | Synthesis | `overdue_balance`, `days_overdue`, `as_of_date` computed in SQL; today's date in the prompt | `test_overdue_is_explicit_in_records` + LLM verdict eval |
| A3 | 36 second-year PG students had no current enrolments (6-course PG pool exhausted) | Data | Research-project courses with an isolated RNG (all seeded values unchanged) | `test_every_active_student_has_current_enrolments` |
| A4 | Name-based question answered "0 credits" (schema linking dropped `enrolments`) | Text-to-SQL | All 10 tables sent, ranked by linking; join guidance | manual (LLM) |
| A5 | "enrolment year" matched the current-courses template (substring `enrol`); an empty template was retried instead of LLM SQL | Template matching | Stricter triggers; empty template → LLM SQL; no default template when an LLM can be specific | manual (LLM) |
| A6 | Unknown student IDs fell through to document retrieval | Entity resolution | `resolve_students` → abstain with "No student record exists" | `test_unknown_student_abstains…` |
| A7 | Answer generation had no LLM error handling (the earlier patch never applied) | Robustness | try/except → extractive fallback, `generation_mode` reported | – |
| A8 | Offline critic accepted unrelated passages via generic words ("use") and stem collisions ("generative" ~ "generation") | Retrieval relevance | Domain stop-words; lexical support needs ≥ 30% of the best FTS score | `test_graph_facts_only_used_when_relevant` |
| A9 | Graph facts were added to the evidence even when unrelated | Synthesis | `graph_is_relevant` gate | same |

## Known limitations
* **Routing:** U05 (re-mark fee) and U16 (FIN-04 due date) route to structured. Answers are still correct via the documents fallback (one extra hop).
* **Keyword search is Postgres FTS, not BM25.** OR semantics plus stemming produce weak single-term matches; the critic compensates.
* **No near-duplicate removal** (an entity card and a policy table can repeat a fact).
* **Department metadata filter** is implemented but not inferred from questions by the pipeline.
* **Offline mode** quotes evidence: it does not judge eligibility, compute refunds, or answer questions no template covers.
* **Student names** are resolved deterministically by full name (value linking); first-name-only or misspelled names are left to the LLM. Duplicate names are reported as ambiguous.
* **Text-to-SQL** quality depends on the LLM; the measured accuracy is for gpt-oss-120b at temperature 0 and may vary run to run; the app now defaults to gpt-oss-120b again, with gpt-oss-20b (spot-checked, not fully evaluated) as the first fallback. Groq free tier allows **8,000 tokens/minute**: a hybrid question uses ≈ 7k, so rapid back-to-back questions are throttled (latency spikes of 20–40 s were observed; warm single questions take ≈ 3 s structured / ≈ 10 s hybrid).
* **Grounding** checks numbers and citations, not every qualitative claim. A wrong-but-real number (e.g. from the wrong row) would pass. A3/A4 show such errors must be caught upstream.
* **LLM evaluation** covered the hybrid subset plus manual checks (free-tier rate limits). Results can vary run to run.
* `CURRENT_DATE` comes from the database clock, so "overdue" depends on the real date.
