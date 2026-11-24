# Project Status

_Last updated: 2026-11-24 (11:45 IST): prototype demo-ready; presentation and prompt log done; demo video next_

## Current state
Working end to end and verified. **148/148 tests**, frontend build passes, offline smoke test 6/6, live smoke test 8/8
(`python -m eval.smoke_test --llm`). The frozen document-RAG pipeline is unchanged (offline retrieval metrics identical
before/after: Recall@5 dense/keyword/hybrid 1.00/0.94/1.00, MRR 0.931/0.853/0.926).

| Area | Status | Measured |
|---|---|---|
| Routing (original set, 37) | ✅ | 94.6% |
| Routing, natural ID-free questions (38) | ✅ natural intake (names, self-described students, "my …" → ask ID, typo-tolerant policy words) | 73.7% → **97.4%** |
| Dynamic Text-to-SQL (32 unseen questions) | ✅ primary path with an LLM | template-first 24/32 → **31/32** (gpt-oss-120b, 1 run) |
| Hybrid synthesis | ✅ complete record sheet + LLM SQL + policy passages | eligibility verdict identical 3/3 runs |
| Document RAG (frozen) | ✅ | Recall@5 1.00 (hybrid) |
| Graph RAG | ⚠️ basic 2-hop relationship facts (milestone C not done) | test-covered |
| MCP server | ✅ 3 tools, verified over stdio with an MCP client | – |
| UI | ✅ plain-language inspector, chat history, dark mode | visual check by user |

## LLM configuration
`.env`: `GROQ_MODEL=openai/gpt-oss-20b` (gpt-oss-120b free daily quota of 200k tokens exhausted on 2026-11-23; each model has
its own quota), `GEMINI_API_KEY` set → automatic fallback to Gemini 2.5 Flash. Groq limit 8k tokens/minute → ~60 s between
demo questions. Delete `GROQ_MODEL` to return to 120b when its quota refills.

## Not done
* Graph RAG upgrade (edge provenance, path retrieval); conversational follow-ups (memory); true BM25 / reranker;
  department filter inference; deployment (set aside by the user).
* Second Text-to-SQL evaluation run (variance) and a full evaluation on gpt-oss-20b (quota).
* Answers do not always say explicitly when part of a question is not covered by the documents (e.g. a grant deadline);
  fixing it needs a one-line change to the frozen answer prompt, pending user approval.

## Exact next steps
1. Add icons and links to the presentation in Canva (`docs/presentation/Unified_Hybrid_RAG_University.pptx`).
2. Record the demo (`docs/DEMO_GUIDE.md`). Run the smoke test before recording.
3. Submit the PPT + `docs/PROMPT_LOG.md`; commit and push.
