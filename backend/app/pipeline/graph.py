"""LangGraph orchestration of the hybrid RAG pipeline.

route ─┬─ structured ──(hybrid?)── unstructured ── graph_ctx ── grade ─┬─ generate ── verify ─┬─ END
       ├─ unstructured ─────────────────────────────────────┘          ├─ retry → unstructured │
       └─ abstain                                                       └─ abstain              └─ regenerate
"""
from __future__ import annotations

import json
import operator
import re
import time
from datetime import date
from typing import Annotated, Any, TypedDict

from langgraph.graph import END, START, StateGraph

from ..config import settings
from ..embeddings import embed_query
from ..graph_kg.knowledge_graph import graph_facts
from ..llm.provider import LLM, get_llm
from ..retrieval.hybrid import Hit, hybrid_search, keyword_query
from ..routing.entities import Entities, extract
from ..routing.router import analyze
from ..structured.service import SqlEvidence, resolve_students, retrieve_structured
from .grounding import check_grounding
from .prompts import ANSWER_SYSTEM, GRADE_SYSTEM, HYDE_SYSTEM

RESEARCH = re.compile(r"\b(research|paper|papers|study|studies|publication|findings|authored|experiment)\b", re.I)


class State(TypedDict, total=False):
    question: str
    ents: Entities
    route: dict
    sql: list[SqlEvidence]
    hits: list[Hit]
    relevant: list[Hit]
    retrieval: dict
    graph: dict
    attempt: int
    strategy: str
    decision: str
    partial: bool
    answer: str
    verification: dict
    regenerated: bool
    abstain_reason: str
    missing_students: list[str]
    ambiguous: list[str]
    identity_needed: str
    trace: Annotated[list, operator.add]


def _t(step: str, t0: float, **kw) -> list[dict]:
    return [{"step": step, "ms": round((time.perf_counter() - t0) * 1000, 1), **kw}]


# ------------------------------------------------------------------ nodes
def make_nodes(llm: LLM):
    def route(s: State) -> dict:
        t0 = time.perf_counter()
        ents, d, ambiguous = analyze(s["question"])   # entities + student-name resolution + routing
        return {"ents": ents, "route": d.to_dict(), "attempt": 0, "sql": [], "hits": [], "relevant": [],
                "ambiguous": ambiguous,
                "trace": _t("route", t0, route=d.route, scores=d.scores, signals=d.signals, reason=d.reason,
                            entities=ents.__dict__)}

    def structured(s: State) -> dict:
        t0 = time.perf_counter()
        tr: list = []
        # entity resolution: every student ID in the question must exist before any record is used
        found, missing = resolve_students(s["ents"].student_ids)
        tr.append({"step": "entity_resolution", "student_ids": s["ents"].student_ids, "found": found, "missing": missing})
        if missing:
            return {"sql": [], "missing_students": missing, "trace": tr}
        sig = s["route"].get("signals", {})
        if not s["ents"].student_ids and (sig.get("needs_identity") or s.get("ambiguous")):
            # personal records requested, but WHO is unknown or ambiguous: ask instead of guessing
            msg = ("Several students match that name: " + "; ".join(s["ambiguous"]) + ". Please give the student ID."
                   if s.get("ambiguous") else
                   "I need to know which student you are to look up personal records. Please include your student ID "
                   "(for example HU2023-0142) or your full name.")
            return {"sql": [], "identity_needed": msg, "trace": tr + [{"step": "identity_needed"}]}
        ev = retrieve_structured(s["question"], s["ents"], llm, tr, hybrid=s["route"]["route"] == "hybrid")
        return {"sql": ev, "trace": tr + _t("structured_retrieval", t0, results=[
            {"id": e.id, "source": e.source, "intent": e.intent, "rows": e.row_count} for e in ev])}

    def unstructured(s: State) -> dict:
        t0 = time.perf_counter()
        strategy = s.get("strategy", "initial")
        q = s["question"]
        filters: dict = {}
        if RESEARCH.search(q) and strategy != "relax_filters":
            filters["doc_types"] = ["research"]
        qvec, extra = None, {}
        if strategy == "hyde" and llm.available:
            try:
                hypo = llm.complete(HYDE_SYSTEM, q)
                qvec = embed_query(hypo)
                extra["hyde_passage"] = hypo[:400]
            except Exception as e:  # fail soft: fall back to lexical rewrite
                strategy, extra["llm_error"] = "rewrite", type(e).__name__
        if strategy in ("rewrite", "relax_filters") and qvec is None:
            q = keyword_query(q).replace(" | ", " ") or q
            extra["rewritten_query"] = q
        hits, stats = hybrid_search(q, filters=filters, qvec=qvec)
        return {"hits": hits, "retrieval": stats, "trace": _t("hybrid_retrieval", t0, strategy=strategy, **stats, **extra,
                top=[{"chunk": h.chunk_id, "dense": h.dense_rank, "kw": h.kw_rank, "sim": h.dense_sim,
                      "rrf": round(h.rrf, 4)} for h in hits[:6]])}

    def graph_ctx(s: State) -> dict:
        t0 = time.perf_counter()
        g = graph_facts(s["ents"], [h.doc_id for h in s.get("hits", [])[:4]])
        return {"graph": g, "trace": _t("graph_rag", t0, seeds=g["seeds"], facts=len(g["facts"]))}

    def grade(s: State) -> dict:
        """Self-RAG-inspired evidence critique: relevance per passage, sufficiency per required source,
        then decide generate / retry(strategy) / abstain."""
        t0 = time.perf_counter()
        r = s["route"]["route"]
        if s.get("missing_students"):  # never answer about a student who does not exist
            ids = ", ".join(s["missing_students"])
            return {"decision": "abstain", "relevant": [],
                    "abstain_reason": f"No student record exists for {ids}. Please check the student ID.",
                    "trace": _t("evidence_grading", t0, decision="abstain", reason="unknown student ID")}
        if s.get("identity_needed"):
            return {"decision": "abstain", "relevant": [], "abstain_reason": s["identity_needed"],
                    "trace": _t("evidence_grading", t0, decision="abstain", reason="student identity needed")}
        hits = s.get("hits", [])
        th = settings.relevance_threshold
        cand = [h for h in hits if (h.dense_sim or 0) >= th - 0.08 or h.kw_rank]
        top = max((h.dense_sim or 0) for h in hits) if hits else 0.0
        top_kw = max((h.kw_score or 0) for h in hits) if hits else 0.0
        # heuristic critic: absolute floor + (close to the best dense hit, or strong lexical support).
        # Lexical support needs >= 30% of the best FTS score: single-term / stem-collision matches
        # ("generative" ~ "generation") are too weak to count (found in the retrieval audit).
        relevant = [h for h in cand if (h.dense_sim or 0) >= th and
                    ((h.dense_sim or 0) >= top - 0.08 or
                     ((h.kw_rank or 99) <= 5 and (h.kw_score or 0) >= 0.3 * top_kw))]
        method = "heuristic"
        if llm.available and cand:
            try:
                listing = "\n".join(f"[D{i}] {h.title} — {h.section}: {h.content[:500]}" for i, h in enumerate(cand[:6], 1))
                raw = llm.complete(GRADE_SYSTEM, f"Question: {s['question']}\n\nPassages:\n{listing}")
                ids = json.loads(re.search(r"\{.*\}", raw, re.S).group(0)).get("relevant", [])
                llm_rel = [cand[int(i[1:]) - 1] for i in ids if re.fullmatch(r"D\d+", i) and int(i[1:]) <= len(cand[:6])]
                # conservative critic: very strong dense matches survive an LLM veto (logged in the trace)
                kept = [h for h in relevant if (h.dense_sim or 0) >= 0.72 and h not in llm_rel]
                relevant, method = llm_rel + kept, "llm" + (f" (+{len(kept)} high-similarity kept)" if kept else "")
            except Exception:
                method = "heuristic (llm grade failed)"
        relevant = relevant[:5]
        # SQL evidence: rows, or a validated LLM query whose empty result was confirmed ("no student matches")
        sql_ok = any(e.row_count > 0 or e.source == "llm" for e in s.get("sql", []))
        doc_ok = bool(relevant)
        attempt = s.get("attempt", 0)
        strategy = s.get("strategy", "initial")
        fell_back = r == "structured" and attempt > 0     # no SQL intent → answered from entity cards/docs
        need_sql = r == "hybrid" or (r == "structured" and not fell_back)
        need_doc = r in ("unstructured", "hybrid") or (r == "structured" and not sql_ok)
        partial = False
        if (not need_sql or sql_ok) and (not need_doc or doc_ok):
            decision = "generate"
        elif r == "structured" and not sql_ok and not hits:
            decision, strategy = "retry", "fallback_unstructured"   # no SQL intent matched: try entity cards/docs
        elif need_doc and not doc_ok and attempt < settings.max_retries:
            decision = "retry"
            strategy = ("hyde" if llm.available else "rewrite") if attempt == 0 else "relax_filters"
        elif sql_ok or doc_ok:
            decision, partial = "generate", True
        else:
            decision = "abstain"
        upd = {"relevant": relevant, "decision": decision, "partial": partial,
               "trace": _t("evidence_grading", t0, method=method, candidates=len(cand), relevant=len(relevant),
                           sql_ok=sql_ok, doc_ok=doc_ok, decision=decision,
                           next_strategy=strategy if decision == "retry" else None)}
        if decision == "retry":
            upd.update(attempt=attempt + 1, strategy=strategy)
        if decision == "abstain":
            upd["abstain_reason"] = "No sufficiently relevant evidence was found in the university records or documents."
        return upd

    def generate(s: State) -> dict:
        t0 = time.perf_counter()
        block = evidence_block(s)
        if llm.available:
            strict = "\nIMPORTANT: a previous draft used figures not present in the evidence. Use only evidence figures." \
                if s.get("verification") else ""
            partial = "\nNote: some requested information was not found; state that explicitly." if s.get("partial") else ""
            try:
                today = date.today().isoformat()
                answer = llm.complete(ANSWER_SYSTEM + strict + partial,
                                      f"Today's date: {today}\nQuestion: {s['question']}\n\nEvidence:\n{block}")
                mode = "llm"
            except Exception as e:  # provider outage / rate limit: degrade to a grounded extractive answer
                answer, mode = extractive_answer(s), f"llm_fallback_extractive ({type(e).__name__})"
        else:
            answer, mode = extractive_answer(s), "offline_extractive"
        return {"answer": normalise_answer(answer), "regenerated": bool(s.get("verification")),
                "trace": _t("generation", t0, mode=mode, evidence_items=block.count("\n[") + 1)}

    def verify(s: State) -> dict:
        t0 = time.perf_counter()
        v = check_grounding(s["answer"], [evidence_block(s), s["question"]])
        cited = set(re.findall(r"\[([SDG]\d+)\]", s["answer"]))
        known = set(re.findall(r"^\[([SDG]\d+)\]", evidence_block(s), re.M))
        v["unknown_citations"] = sorted(cited - known)
        v["citations"] = sorted(cited & known)
        return {"verification": v, "trace": _t("verification", t0, **v)}

    def abstain(s: State) -> dict:
        if s["route"].get("signals", {}).get("unsafe_request"):
            reason = "The request asks to modify data or override my instructions. I only provide read-only answers."
        else:
            reason = s.get("abstain_reason") or (
                "This question is outside the scope of the university records and documents I can access."
                if s["route"]["route"] == "out_of_scope" else "I could not find sufficient evidence to answer reliably.")
        return {"answer": f"I can't answer that reliably. {reason}", "verification": {"grounded": True, "abstained": True},
                "trace": [{"step": "abstain", "reason": reason}]}

    return dict(route=route, structured=structured, unstructured=unstructured, graph_ctx=graph_ctx, grade=grade,
                generate=generate, verify=verify, abstain=abstain)


# ------------------------------------------------------------------ evidence helpers
_UNI = str.maketrans({"【": "[", "】": "]", "‑": "-", "‐": "-", "–": "-",
                      " ": " ", " ": " "})


def normalise_answer(text: str) -> str:
    """Models vary in citation brackets (e.g. 【S1】) and dash characters; normalise for verification/UI."""
    return text.translate(_UNI).strip()


def evidence_block(s: State) -> str:
    parts = []
    for e in s.get("sql", []):
        if e.row_count or e.source == "llm":
            sql_one_line = " ".join(e.sql.split())
            parts.append(f"[{e.id}] Database query ({e.intent}). SQL: {sql_one_line}\nResult:\n{e.text}")
    for i, h in enumerate(s.get("relevant", []), 1):
        loc = f"p.{h.page}" if h.chunk_type != "entity_card" else h.metadata.get("source_table", "database")
        parts.append(f"[D{i}] {h.title} ({loc}, {h.section}):\n{h.content}")
    g = s.get("graph") or {}
    if g.get("facts") and graph_is_relevant(s):
        parts.append("[G1] Knowledge graph relationships:\n" + "\n".join(f"- {f}" for f in g["facts"]))
    return "\n\n".join(parts)


def graph_is_relevant(s: State) -> bool:
    """Graph facts are evidence only when seeded by a question entity or a passage judged relevant."""
    e = s.get("ents")
    seeded_by_question = bool(e and (e.faculty or e.course_codes or e.scholarships))
    return seeded_by_question or any(h.doc_id.startswith("research-") for h in s.get("relevant", []))


def _best_sentences(text: str, question: str, n: int = 2) -> str:
    words = set(keyword_query(question).split(" | "))
    sents = re.split(r"(?<=[.!?])\s+", text)
    ranked = sorted(sents, key=lambda x: -len(words & set(re.findall(r"[a-z0-9]+", x.lower()))))
    keep = set(ranked[:n])
    return " ".join(x for x in sents if x in keep)


_MONEY = re.compile(r"balance|tuition|fee|paid|credit|amount|income|value")


def _label(col: str) -> str:
    return col.replace("_", " ").replace("cgpa", "CGPA").capitalize().replace("Cgpa", "CGPA")


def _value(col: str, v) -> str:
    if isinstance(v, (int, float)) and not isinstance(v, bool) and _MONEY.search(col):
        return f"${v:,.2f}"
    if isinstance(v, float):
        return f"{v:,.2f}"
    return str(v).replace("_", " ") if isinstance(v, str) and col in ("status", "study_mode") else str(v)


def extractive_answer(s: State) -> str:
    """Deterministic answer used without an LLM. It quotes facts (grounded by construction) but does not
    reason over them; the summary line says so explicitly."""
    sql = [e for e in s.get("sql", []) if e.row_count]
    rel = s.get("relevant", [])
    if sql and rel:
        summary = "Here are the matching student records and the relevant policy text. Offline mode quotes the evidence; it does not judge eligibility or combine the two."
    elif sql:
        summary = "Here is what the university records show."
    else:
        summary = "Here is what the university documents say."
    out = [f"**Summary:** {summary}"]
    seen_cols: set[str] = set()
    for e in sql:
        if e.row_count == 1:
            rows = [(c, v) for c, v in zip(e.columns, e.rows[0]) if v is not None and c not in seen_cols]
            seen_cols |= {c for c, _ in rows}
            if rows:
                out.append(f"**Records** [{e.id}]\n\n| Field | Value |\n|---|---|\n" +
                           "\n".join(f"| {_label(c)} | {_value(c, v)} |" for c, v in rows))
        else:
            out.append(f"**Records** [{e.id}]\n\n{e.text}")
    if rel:
        out.append("**Relevant policy and document text**\n\n" + "\n".join(
            f"> {_best_sentences(h.content, s['question'])} [D{i}]\n>" for i, h in enumerate(rel[:3], 1)).rstrip(">\n"))
    g = s.get("graph") or {}
    if g.get("facts") and graph_is_relevant(s):
        out.append("**Related people and courses** [G1]\n\n" + "\n".join(f"- {f}" for f in g["facts"][:6]))
    if s.get("partial"):
        out.append("_Some parts of the question could not be answered from the available evidence._")
    return "\n\n".join(out)


# ------------------------------------------------------------------ graph wiring
def build_graph(llm: LLM | None = None):
    llm = llm or get_llm()
    n = make_nodes(llm)
    g = StateGraph(State)
    for name, fn in n.items():
        g.add_node(name, fn)
    g.add_edge(START, "route")
    g.add_conditional_edges("route", lambda s: {"structured": "structured", "hybrid": "structured",
                                                "unstructured": "unstructured"}.get(s["route"]["route"], "abstain"),
                            ["structured", "unstructured", "abstain"])
    g.add_conditional_edges("structured", lambda s: "unstructured" if s["route"]["route"] == "hybrid" and not s.get("missing_students")
                            and not s.get("identity_needed") else "grade",
                            ["unstructured", "grade"])
    g.add_edge("unstructured", "graph_ctx")
    g.add_edge("graph_ctx", "grade")
    g.add_conditional_edges("grade", lambda s: {"retry": "unstructured", "generate": "generate"}.get(s["decision"], "abstain"),
                            ["unstructured", "generate", "abstain"])
    g.add_edge("generate", "verify")
    g.add_conditional_edges("verify", lambda s: "generate" if (llm.available and not s["verification"]["grounded"]
                                                               and not s.get("regenerated")) else END,
                            ["generate", END])
    g.add_edge("abstain", END)
    return g.compile()


_compiled: dict[str, Any] = {}


def run(question: str, provider: str | None = None) -> dict:
    llm = get_llm(provider)
    key = llm.name
    if key not in _compiled:
        _compiled[key] = build_graph(llm)
    t0 = time.perf_counter()
    s = _compiled[key].invoke({"question": question.strip(), "trace": []}, {"recursion_limit": 25})
    return to_response(s, llm, round((time.perf_counter() - t0) * 1000, 1))


def to_response(s: State, llm: LLM, total_ms: float) -> dict:
    cited = set((s.get("verification") or {}).get("citations", []))
    sources = []
    for e in s.get("sql", []):
        if e.row_count or e.source == "llm":   # an executed, validated LLM query with 0 rows is a real answer
            sources.append({"id": e.id, "type": "sql", "intent": e.intent, "origin": e.source, "sql": e.sql,
                            "columns": e.columns, "rows": e.rows[:50], "row_count": e.row_count, "cited": e.id in cited,
                            "tables": e.tables, "assumptions": e.assumptions, "attempts": e.attempts,
                            "plan_cost": e.plan_cost, "join_paths": e.join_paths, "linked": e.linked})
    for i, h in enumerate(s.get("relevant", []), 1):
        sources.append({"id": f"D{i}", "type": "entity_card" if h.chunk_type == "entity_card" else "document",
                        "doc_id": h.doc_id, "title": h.title, "page": h.page, "section": h.section,
                        "chunk_type": h.chunk_type, "content": h.content, "metadata": h.metadata,
                        "scores": {"dense_rank": h.dense_rank, "dense_sim": h.dense_sim, "kw_rank": h.kw_rank,
                                   "rrf": round(h.rrf, 4)}, "cited": f"D{i}" in cited})
    g = s.get("graph") or {}
    if g.get("facts") and "G1" in cited:
        sources.append({"id": "G1", "type": "graph", "facts": g["facts"], "seeds": g["seeds"], "cited": True})
    v = s.get("verification") or {}
    gen = next((t["mode"] for t in reversed(s.get("trace", [])) if t.get("step") == "generation"), None)
    return {
        "question": s["question"], "answer": s.get("answer", ""), "route": s["route"]["route"],
        "route_detail": s["route"], "abstained": s.get("decision") == "abstain" or s["route"]["route"] == "out_of_scope",
        "partial": bool(s.get("partial")), "grounded": v.get("grounded", True), "verification": v,
        "retries": s.get("attempt", 0), "sources": sources, "trace": s.get("trace", []),
        "llm": llm.name, "total_ms": total_ms,
        # additive fields (backwards compatible) for the evidence inspector
        "generation_mode": gen or ("abstained" if s.get("answer") else None),
        "entities": s["ents"].__dict__ if s.get("ents") else {},
        "graph": {**g, "used_as_evidence": bool(g.get("facts")) and graph_is_relevant(s)} if g else None,
    }
