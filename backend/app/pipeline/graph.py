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
from typing import Annotated, Any, TypedDict

from langgraph.graph import END, START, StateGraph

from ..config import settings
from ..embeddings import embed_query
from ..graph_kg.knowledge_graph import graph_facts
from ..llm.provider import LLM, get_llm
from ..retrieval.hybrid import Hit, hybrid_search, keyword_query
from ..routing.entities import Entities, extract
from ..routing.router import get_router
from ..structured.service import SqlEvidence, retrieve_structured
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
    trace: Annotated[list, operator.add]


def _t(step: str, t0: float, **kw) -> list[dict]:
    return [{"step": step, "ms": round((time.perf_counter() - t0) * 1000, 1), **kw}]


# ------------------------------------------------------------------ nodes
def make_nodes(llm: LLM):
    def route(s: State) -> dict:
        t0 = time.perf_counter()
        ents = extract(s["question"])
        d = get_router().route(s["question"], ents)
        return {"ents": ents, "route": d.to_dict(), "attempt": 0, "sql": [], "hits": [], "relevant": [],
                "trace": _t("route", t0, route=d.route, scores=d.scores, signals=d.signals, reason=d.reason,
                            entities=ents.__dict__)}

    def structured(s: State) -> dict:
        t0 = time.perf_counter()
        tr: list = []
        ev = retrieve_structured(s["question"], s["ents"], llm, tr)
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
        hits = s.get("hits", [])
        th = settings.relevance_threshold
        cand = [h for h in hits if (h.dense_sim or 0) >= th - 0.08 or h.kw_rank]
        top = max((h.dense_sim or 0) for h in hits) if hits else 0.0
        # heuristic critic: absolute floor + close to the best hit, or lexical support from FTS (top-5)
        relevant = [h for h in cand if (h.dense_sim or 0) >= th and
                    ((h.dense_sim or 0) >= top - 0.08 or (h.kw_rank or 99) <= 5)]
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
        sql_ok = any(e.row_count > 0 for e in s.get("sql", []))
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
            answer = llm.complete(ANSWER_SYSTEM + strict + partial, f"Question: {s['question']}\n\nEvidence:\n{block}")
            mode = "llm"
        else:
            answer, mode = extractive_answer(s), "extractive"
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
        if e.row_count:
            sql_one_line = " ".join(e.sql.split())
            parts.append(f"[{e.id}] Database query ({e.intent}). SQL: {sql_one_line}\nResult:\n{e.text}")
    for i, h in enumerate(s.get("relevant", []), 1):
        loc = f"p.{h.page}" if h.chunk_type != "entity_card" else h.metadata.get("source_table", "database")
        parts.append(f"[D{i}] {h.title} ({loc}, {h.section}):\n{h.content}")
    g = s.get("graph") or {}
    if g.get("facts"):
        parts.append("[G1] Knowledge graph relationships:\n" + "\n".join(f"- {f}" for f in g["facts"]))
    return "\n\n".join(parts)


def _best_sentences(text: str, question: str, n: int = 2) -> str:
    words = set(keyword_query(question).split(" | "))
    sents = re.split(r"(?<=[.!?])\s+", text)
    ranked = sorted(sents, key=lambda x: -len(words & set(re.findall(r"[a-z0-9]+", x.lower()))))
    keep = set(ranked[:n])
    return " ".join(x for x in sents if x in keep)


def extractive_answer(s: State) -> str:
    """Deterministic answer used when no LLM is configured: grounded by construction."""
    out = []
    for e in s.get("sql", []):
        if e.row_count == 1:
            out.append(f"**From university records** [{e.id}]:\n" +
                       "\n".join(f"- {c.replace('_', ' ')}: **{v}**" for c, v in zip(e.columns, e.rows[0]) if v is not None))
        elif e.row_count:
            out.append(f"**From university records** [{e.id}]:\n{e.text}")
    rel = s.get("relevant", [])
    if rel:
        out.append("**From university documents:**\n" + "\n".join(
            f"- {_best_sentences(h.content, s['question'])} [D{i}]" for i, h in enumerate(rel[:3], 1)))
    g = s.get("graph") or {}
    if g.get("facts") and (s["ents"].faculty or any(h.doc_id.startswith("research-") for h in rel)):
        out.append("**Related entities** [G1]:\n" + "\n".join(f"- {f}" for f in g["facts"][:6]))
    if s.get("partial"):
        out.append("_Some parts of the question could not be answered from the available evidence._")
    out.append("_Offline extractive mode (no LLM configured): evidence is quoted, not synthesised._")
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
    g.add_conditional_edges("structured", lambda s: "unstructured" if s["route"]["route"] == "hybrid" else "grade",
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
        if e.row_count:
            sources.append({"id": e.id, "type": "sql", "intent": e.intent, "origin": e.source, "sql": e.sql,
                            "columns": e.columns, "rows": e.rows[:50], "row_count": e.row_count, "cited": e.id in cited})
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
    return {
        "question": s["question"], "answer": s.get("answer", ""), "route": s["route"]["route"],
        "route_detail": s["route"], "abstained": s.get("decision") == "abstain" or s["route"]["route"] == "out_of_scope",
        "partial": bool(s.get("partial")), "grounded": v.get("grounded", True), "verification": v,
        "retries": s.get("attempt", 0), "sources": sources, "trace": s.get("trace", []),
        "llm": llm.name, "total_ms": total_ms,
    }
