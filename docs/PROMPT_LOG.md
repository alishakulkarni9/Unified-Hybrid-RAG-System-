# Prompt Log

Real prompts given to Claude Code (Opus 5.5) during development, with their purpose and outcome. Entries are appended in order and never fabricated. Long prompts appear verbatim under "Full text".

| # | Date | Milestone | Purpose | Outcome |
|---|---|---|---|---|
| P1 | 2026-11-23 | M0 | Define the project and its constraints (stack, quality bar, security, docs, Git rules, workflow), and ask for planning + foundation only | Workspace and Git inspected read-only (empty folder, not a repo; no Docker/Postgres). Architecture, decisions, deadline-aware roadmap and risks proposed. Created CLAUDE.md, docs/*.md and .env.example. README.md/.gitignore were left untouched to avoid clashing with the GitHub versions. Waiting for approval. |
| P2 | 2026-11-23 | M0 | Pasted the company's tech-stack options and evaluation criteria (routing intelligence, data synthesis quality, schema mapping). Asked for a stack re-evaluation that favours the company-named technologies, why ChromaDB was not considered, and a decision for every layer before implementation | Revised stack proposal: LangGraph/LangChain adopted for orchestration, a schema-mapping layer added (schema-linking embeddings + table-to-text entity cards), Graph RAG and MCP promoted to Tier 2, ChromaDB vs pgvector vs Qdrant compared. Waiting for user decisions. |
| P3 | 2026-11-23 | M0 | Answers to the open decisions: choose the DB hosting that gives the best UX for a recorded demo video; approve the stack but only with technologies guaranteed to work smoothly under the time limit; repo not yet connected; asked for reminders to commit at each stage | Locked Neon (managed pgvector) and the stack in DECISIONS.md (D1–D20). Deprioritised the reranker and RAGAS to Tier 3. Added the commit-reminder rule and a Python 3.12 note to CLAUDE.md. Listed the setup actions for the user. |

### P3 — Full text
```
1. Choose which ever will keep user experience good because i might make a demo video to put a link in the ppt as there is no way i cap present my idea in person. That will only be possible if i qualify to the nest round.
2. Yes, however I'd like you to take into consideration the time constraint to build everything end-to-end. So please involve technologies which will be guranteed to work smoothly and get implemented comfortably.
3. Not yet. I have the repo made in github.I would like reminders from you to commit changes at stages as I would like to make commits myself.
```
| P4 | 2026-11-23 | M1–M9 | Check the repo connection (README/.gitignore missing locally). Urgent: `.env` not ignored. Build the whole project end-to-end efficiently without compromising quality, taking approvals at stages | Found the local `main` has no shared history with GitHub (gave a fix). Merged GitHub's .gitignore with project rules and verified `.env` was never committed. Built and verified the full system: seeded Neon data, ingestion, hybrid retrieval, Text-to-SQL with 4-layer safety, LangGraph Self-RAG pipeline, Graph RAG, MCP, React UI, 60 tests, evaluation harness. Fixed 10 bugs found by testing (see TESTING.md). |

### P4 — Full text
```
1. please check if i have connected to my repo now?. I have pasted to 2api keys in my .env, however i still cant see the readme and .gitignore i had checked on github when i made the repo.
2. Now secondly and most importantly, i want to efficently use my tokens, and build this project flawlessly. So if the setup is good and in-place, i'd like you to now kick start the implementation. I feel going module wise through all of them might end up reaching the limit and i really have a time crunch on this project. Also considering the fact that i cannot afford compromising on the quality of this project.
3. So take my approvals on stages, but now lets build the project end-to-end
```
Follow-up (during the build, when a git inspection command was declined): "please please i need to add my .env to .gitignore i forgot. please help me fix it" — outcome: .gitignore created immediately; `git check-ignore` confirmed `.env` is ignored; `git log --all -- .env` confirmed it was never committed.

### Prompts used inside the application (in `backend/app/pipeline/prompts.py`, `structured/service.py`)
| Prompt | Purpose | Outcome / iteration |
|---|---|---|
| `ANSWER_SYSTEM` | Grounded synthesis with mandatory citations, exact figures, policy → record → conclusion | v2 added "not verifiable instead of assuming" and "trust SQL ORDER BY/LIMIT" after spot checks showed "assumed satisfied" and a misread LIMIT 1 |
| `GRADE_SYSTEM` | Self-RAG relevance critic (JSON) | v2: a passage is relevant if it answers *any part*, even without the specific student. v1 rejected all policy passages for student-specific questions. |
| `HYDE_SYSTEM` | Hypothetical passage for retry retrieval | Used only on low-evidence retries |
| `SQL_SYSTEM` | Schema-linked Text-to-SQL (one SELECT, current term, balance = SUM) | Validated by sqlglot; one self-repair round with the validator error |
| P5 | 2026-11-23 | Audit + redesign | Six-phase request: full codebase walkthrough; audit retrieval, Text-to-SQL and hybrid synthesis (incl. a reported HU2023-0142 / HU2024-0057 mismatch); improve the evaluation; redesign the frontend as "University Intelligence Assistant" with an optional evidence inspector; strict constraints (no hardcoded answers, no git writes, `.env` untouched); final verification and handoff | Mismatch traced to UI state (evidence panel bound to a stale selection + a placeholder suggesting HU2024-0057); the backend never mixed records (4/4 runs + tests). The audit found and fixed 8 more defects (A2–A9 in TESTING.md), including a wrong eligibility verdict (overdue not inferred), a data gap (36 PG students without courses) and a wrong LLM-SQL answer (schema linking). +31 tests (91 total), verdict evaluation (4/4 in LLM mode), CODEBASE_WALKTHROUGH.md, redesigned UI with a per-answer inspector and separate status indicators. |

The full text of P5 was pasted by the user. Summary of its explicit requirements: Phases 1–6 as listed above. It was supplied as a
pasted document titled "Project Audit, Codebase Walkthrough, RAG Validation & UI Redesign".

### Prompt changes in this round (`backend/app/pipeline/prompts.py`, `structured/service.py`)
| Prompt | Change | Reason |
|---|---|---|
| `ANSWER_SYSTEM` v3 | Answer-first format (**Answer:** → Key facts → Policy → criteria table with ✅/❌/❔ → **Conclusion**), non-technical wording, "only use records of the person asked about", contradiction handling, overdue judged only from explicit fields, today's date supplied | Readable answers for end users (Phase 4); audit A2 |
| `SQL_SYSTEM` v2 | Join guidance (current courses = enrolments ⋈ courses; names via first/last name); "tables listed most relevant first"; resolved IDs as hints in the user message | Audit A4/A5 |

| P6 | 2026-11-23 | Upgrade plan | Pasted two documents: (1) a backend upgrade brief: study RAGFlow and the "SQL-and-RAG-agent-using-Langgraph" repo from source, inspect the project, propose dynamic LLM Text-to-SQL (templates must not stay primary), meaningful Graph RAG, hybrid synthesis, security, light/dark theme, tests/docs, milestones B–E with stops; (2) a scope restriction: **the unstructured RAG pipeline is frozen**; only the structured Text-to-SQL pipeline may change; Graph RAG only if narrowly scoped and approved; shared files flagged | Both repos read at source level (RAGFlow `main` is now Go: `useSQL`, `ExeSQL`, `kg_service`; the SQL+RAG agent is notebooks plus one tool that executes unvalidated SQL and has no licence). A Groq baseline showed the template hijack ("higher CGPA than HU2023-0142" → one profile row) and inconsistent metric definitions. Plan delivered: schema context, value linking, glossary/views, JSON plan, validator v2, cost guard, bounded repair; frozen/structured/shared file lists. Waited for approval. |
| P7 | 2026-11-23 | B | Approval: "i think the edge decisions, make them on the fly based on the complexity. also i dont think the above things would take more than an hour. so i gues we should just begin with it now." | Milestone B implemented (D36–D46). Decisions taken: governed views yes, `household_income` stays queryable with a prompt rule, Graph RAG kept as Milestone C. Results in TESTING.md. |

| P8 | 2026-11-24 | B/E | Asked whether templates were really replaced so unseen queries work; progress; polish for quick testing; PPT and prompts document still to do. Then: "why am i not shown the work…", the Groq limit ("my entire project … depends on the llm"), and how to set the model in `.env` | Explained the Groq daily token quota (200k/day on gpt-oss-120b, per organisation, not per key). Verified `openai/gpt-oss-20b` (separate quota) on the demo questions; the user added `GROQ_MODEL` and `GEMINI_API_KEY` to `.env`. Added dark mode, removed the footer, smoke test, long-list answer fix. |
| P9 | 2026-11-24 | UI + fix | "remove the example questions from the panel on the left, and instead show the previous chats … do not show the name of the api key used, or any backend information"; the same eligibility question once said "cannot confirm" | Read-only chat history; plain-language UI. Root cause: the LLM SQL omitted fee columns → complete record sheet for hybrid questions (D47); 3/3 identical verdicts. |
| P10 | 2026-11-24 | Verification | "You want to demonstrate a previously unseen question, the schema context retrieved, the SQL generated, the validation performed, the actual database result, and the final grounded answer" (then: confirm the backend, not the frontend) | Traced an unseen question through every backend stage; ground truth matched; found and fixed a rows-vs-entities counting bug (22 vs 14). |
| P11 | 2026-11-24 | Intake | "Have a query with ID in it makes it too artificial. We need to show how a simple query asked by student, in english is broken down into embeddings and correctly routed" | Natural intake (D49): name → ID, self-described students, "my …" → ask for ID, ambiguous names; routing on 38 natural questions 73.7% → 97.4%; routing explanation in the inspector. |
| P12 | 2026-11-24 | Docs + PPT | Check all docs are updated, honest feedback on the features, slide content | Docs refreshed; feedback and a 10-slide outline given. |
| P13 | 2026-11-24 | Presentation | Shared a reference diagram: "make me a clean system architecture for our working prototype … text clear enough to be read from the slide … colours and design minimalistic" | `docs/assets/architecture.{png,svg}` generated from code (`make_architecture.py`), checked visually and corrected (labels overlapping arrows). |
| P14 | 2026-11-24 | Presentation | Shared the Canva template (PDF) and the submission rules: "make the ppt … an editable file which i can edit in canva … STRONG CONTENT, INTENT COVERED … Do not use example … Give the tech stack, and Explain each process in the pipeline effectively" (icons and links to be added by the user) | 10-slide editable deck `docs/presentation/Unified_Hybrid_RAG_University.pptx` (generator `build_deck.js`, pptxgenjs) in the template's style: title + contents, problem/solution, architecture, routing, Text-to-SQL, document RAG + synthesis, tech stack, evaluation + design decisions, prototype, thank you. Validated, rendered through PowerPoint and visually checked; layout fixes applied. |
| P15 | 2026-11-24 | Testing | Pasted UI results of the hybrid sample questions, then "Is Aarav Sharma eligive for the Merit Excellence Scholarship?" answered "eligible" from records only | All 3 hybrid samples verified live. The typo removed the policy signal: added typo-tolerant policy matching + 3 regression tests; live answer now "not eligible (overdue $1,325)"; 148 tests pass. |

### Prompts added in Milestone B (`backend/app/structured/text_to_sql.py`, `glossary.py`)
| Prompt | Purpose | Iteration |
|---|---|---|
| `SYSTEM` (Text-to-SQL) | JSON plan `{intent, tables, assumptions, sql}`; resolved values used exactly; glossary definitions; record identifiers + filter columns returned; ties kept for "top" questions; "cannot answer" allowed | v2 (rule 9) after a Groq run computed `eligible = TRUE` in SQL from `min_cgpa` alone: SQL returns facts, never eligibility verdicts. Rule 8 refined so need-based awards (`award_type = 'need'`) select household income. |
| `HYBRID_CONTEXT` | On the hybrid route: return the facts a policy could test (profile, fee status, load, scholarships held) | Added with rule 9 |
| `SELF_DESCRIBED_CONTEXT` | Hybrid question from a student describing themselves (no record): return catalogue data (scholarship criteria, programme levels, …), never look up an individual | Added with natural intake (P11) |
| Repair feedback | Exact validator / PostgreSQL / cost / empty-result / missing-key message + previous SQL | Bounded to 2 repairs |
| `GLOSSARY` | One definition per business concept (current term, population, outstanding balance, enrolled, department ownership) | Added after the baseline computed the same average two different ways |

---

## P2 — Full text

```
Possible Technology Stack Options
Students can select and combine any relevant tools to build their solution:
• Core Patterns: Graph RAG, Self-RAG, Tabular RAG (Table-to-Text), Text-to-SQL
Routing, Hybrid Search
• AI & Architecture: Large Language Models (LLMs), Orchestration Agents
(LangChain, LlamaIndex), Semantic Routers, Hypothetical Document
Embeddings (HyDE) for intent alignment
• Infrastructure & Integration: Vector Databases with Metadata Filtering (e.g.,
pgvector, Qdrant, Pinecone), Relational DBs (e.g., PostgreSQL, MySQL), Model
Context Protocol (MCP) for enterprise data connectors
Evaluation Criteria
• Routing Intelligence: The accuracy and efficiency of the system's router in
determining whether to hit the structured database, the unstructured vector
store, or orchestrate a joint query.
• Data Synthesis Quality: How effectively the final LLM merges structured
metrics (like numbers and dates) with unstructured narrative context without
losing precision or formatting.
• Schema Mapping: The sophistication of how structured tables are chunked,
tagged with metadata, or translated to vector embeddings to allow seamless

Consider this once again. And come back with the suggested techstack(why wasnt chroma db in the options u gave ?). In my opinion, it could be vital to make use of the technologies the company has mention in the requirements doc. It is important for me to decide on the tech stack for every part in this project before we kickstart with the actual implementation.
```

---

## P1 — Full text

```
# Project: Unified Hybrid RAG for Structured and Unstructured Enterprise Intelligence

I am building this project for a highly important internship selection round. The submission deadline is in around 15 hours.

I want to build an ambitious, polished and technically convincing University Intelligence Assistant that can intelligently retrieve, combine and reason over:
This project, ppt and the prompts documenation is immensely important as it decides if i qualify for the next round or not. The technology stack is very important along with its implementation. I am very close to getting my opportunity and i really want to leave no stone unturned.

- Structured data: student records, fee ledgers, course enrolments, timetables and academic records.
- Unstructured data: student handbooks, scholarship policies, research papers and university documents.

The system must intelligently determine whether a question requires structured retrieval, unstructured retrieval or BOTH, coordinate the retrieval processes and generate accurate, source-grounded answers.

I want genuine engineering quality, not a basic chatbot or a superficial RAG demonstration.

## 1. Technology requirements

The problem statement explicitly suggests:

Graph RAG, Self-RAG, Tabular RAG / Table-to-Text, Text-to-SQL, Hybrid Search, LLMs, LangChain/LlamaIndex, Semantic Routers, HyDE, vector databases with metadata filtering, relational databases and MCP.

Evaluate and incorporate these technologies meaningfully.

My proposed stack:

- Frontend: React + TypeScript + Vite.
- Backend: Python + FastAPI.
- Database: PostgreSQL + pgvector.
- Embeddings: Sentence Transformers.
- Document parsing: PyMuPDF.
- Orchestration: LangChain.
- Retrieval: dense vector search + BM25/keyword search + Reciprocal Rank Fusion.
- Routing: semantic query router.
- Structured retrieval: schema-aware, validated, read-only Text-to-SQL.
- Tabular RAG: table-to-text and structured data interpretation.
- Advanced retrieval: HyDE.
- Answer verification: Self-RAG-inspired evidence evaluation and controlled retries.
- Graph retrieval: lightweight knowledge graph for entity relationships.
- Integration: MCP server exposing selected retrieval tools.
- Testing: Pytest and retrieval evaluation.

Critically assess this stack. Suggest better alternatives only when there is a concrete technical reason.

Classify features as:
1. Essential for a functioning product.
2. High-value advanced capabilities.
3. Optional extensions if time permits.

Do not implement technologies merely to mention them in the PPT.

## 2. Product quality requirements

The final product should include:

- A polished, professional frontend.
- Document ingestion and processing.
- Structured database ingestion.
- Dense and keyword-based retrieval.
- Intelligent routing between retrieval paths.
- Hybrid retrieval and evidence fusion.
- Safe Text-to-SQL execution.
- Source attribution and citations.
- Grounded answer generation.
- Retrieval failure handling and appropriate abstention.
- Meaningful test cases and evaluation metrics.

Use realistic but fictional university sample data. Keep data generation reproducible.

Security requirements:
- SQL must be read-only and restricted to approved tables.
- Never expose credentials or API keys.
- Use environment variables and an .env.example.
- Never commit secrets or local virtual environments.
- Numerical answers must be grounded in actual database results.

I have not selected an LLM API provider yet. Do not block development on this. Design a provider-independent interface with a mock/deterministic fallback so we can integrate Groq or Gemini later.

## 3. Mandatory documentation and context preservation

The project must remain understandable across fresh Claude Code sessions.

Maintain these files:

- README.md: professional overview, features, architecture, installation, execution and demo instructions.
- CLAUDE.md: concise persistent instructions for future Claude sessions.
- docs/PROJECT_STATUS.md: completed work, current milestone, blockers and exact next steps.
- docs/ARCHITECTURE.md: architecture and data flow.
- docs/DECISIONS.md: technology decisions and trade-offs.
- docs/PROMPT_LOG.md: actual prompts used, their purpose and outcomes.
- docs/TESTING.md: test cases, results and known issues.
- docs/DEMO_GUIDE.md: reproducible demonstration scenarios.

IMPORTANT:
- README.md and .gitignore already exist because I created the GitHub repository with these options enabled.
- Inspect and preserve them. Do not overwrite existing useful content.
- Update README.md as the implementation progresses.
- Record actual prompts and outcomes in PROMPT_LOG.md. Never fabricate them.
- Update PROJECT_STATUS.md after every meaningful milestone.
- Keep CLAUDE.md concise to preserve context and token usage.
- Include exact setup, execution and testing commands.
- At the end of each milestone, provide a concise handoff summary.

## 4. GitHub rules — strictly enforced

I manage Git operations personally.

NEVER:
- Run git add, commit, push, pull, merge or rebase.
- Change Git configuration.
- Initialize a new repository or alter its remote configuration.
- Overwrite existing Git history.
- Commit secrets.

You may inspect Git status, remotes, branches and diffs using read-only commands. Report whether my existing local workspace is connected to the GitHub repository. If it is not, explain what I need to do without changing anything.

Maintain an appropriate Python/Node .gitignore and .env.example.

## 5. Efficient Claude Code workflow

My Claude usage is limited, so work efficiently:

- Do not repeatedly inspect the entire project.
- Avoid unnecessary explanations and lengthy responses.
- Do not regenerate working files unnecessarily.
- Use focused changes and modular implementation.
- Avoid unnecessary dependencies.
- Do not implement multiple major milestones in one enormous change.
- Test each meaningful component.
- Report changed files, test results and next steps concisely.
- Reuse the documentation and project context rather than asking me to repeat information.
- Do not run lengthy or unnecessary commands without explaining their purpose.
- Do not claim something works without verifying it.

Work milestone by milestone and wait for my approval at major architectural checkpoints.

## 6. Your first task — planning and project foundation only

Before writing application code:

1. Inspect the current workspace and existing README.md, .gitignore and Git configuration/status (read-only).
2. Assess the problem statement and its evaluation criteria.
3. Propose the final architecture and technology stack.
4. Explain how the suggested technologies will be incorporated.
5. Create a deadline-aware implementation plan, prioritising a working end-to-end system.
6. Identify technical risks and practical mitigations.
7. Create the documentation files described above, preserving existing files.
8. Establish the persistent rules in CLAUDE.md.

For each milestone, state its objective, expected deliverables, dependencies and verification method.

**Do not start implementing the application yet.**

Return a concise but technically substantive architecture proposal, implementation roadmap, Git status assessment and list of documentation files created. Wait for my approval before beginning application development.
```
