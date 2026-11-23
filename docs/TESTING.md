# Testing & Evaluation

_No tests yet (M0). This file records the planned suite; results are added per milestone._

## Commands (to be finalised in M1)
```powershell
cd backend
pytest -q                      # unit + integration (uses LLM_PROVIDER=mock)
python -m eval.run_eval        # retrieval/routing/answer metrics -> eval/results/*.json
```

## Planned test suites
| Area | Test cases | Pass criterion |
|---|---|---|
| SQL safety | DROP/DELETE/UPDATE/INSERT, `;`-stacked statements, comments, non-allowlisted tables (`pg_catalog`, `pg_user`), `pg_sleep`, `COPY`, `SET ROLE`, CTE-wrapped DML, missing LIMIT | All rejected by validator; DB role also denies writes |
| SQL correctness | Template intents (fee balance, GPA, enrolment counts, timetable) | Results equal reference values computed directly from the seeded data |
| Chunking / parsing | Page numbers preserved, tables serialised, no empty chunks | Deterministic chunk counts per doc |
| Retrieval | Golden queries → expected doc/page | Recall@5, MRR; hybrid ≥ max(dense, keyword) |
| Routing | ~45 labelled queries (structured / unstructured / hybrid / out-of-scope) | Accuracy, confusion matrix |
| Grounding | Answers containing numbers not present in evidence | Detected and blocked |
| Abstention | Unanswerable / out-of-scope queries | Abstains; no fabricated citation |
| API | `/api/ask`, `/api/health` | Schema-valid responses |

## Results log
_(append per milestone: date · suite · result · notes)_

## Known issues
_None yet._
