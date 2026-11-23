"""Lightweight knowledge graph (Graph RAG). Built in memory with networkx from the relational
tables and document metadata: faculty-TEACHES->course, course-OFFERED_BY->department,
faculty-AUTHORED->paper, department-OFFERS->programme, scholarship-DEFINED_IN->policy.
Used to add multi-hop relationship facts (e.g. paper -> author -> courses taught)."""
from __future__ import annotations

from functools import lru_cache

import networkx as nx

from ..db import query
from ..routing.entities import Entities


@lru_cache(maxsize=1)
def get_graph() -> nx.MultiDiGraph:
    g = nx.MultiDiGraph()
    for dept_id, name, head in query("SELECT dept_id, name, head_of_dept FROM uni.departments"):
        g.add_node(f"dept:{dept_id}", label=name, type="department")
    for fid, name, dept, area in query("SELECT faculty_id, full_name, dept_id, research_area FROM uni.faculty"):
        g.add_node(f"fac:{fid}", label=name, type="faculty", research=area)
        g.add_edge(f"fac:{fid}", f"dept:{dept}", rel="MEMBER_OF")
    for code, title, dept, fid in query("SELECT course_code, title, dept_id, faculty_id FROM uni.courses"):
        g.add_node(f"course:{code}", label=f"{code} {title}", type="course")
        g.add_edge(f"fac:{fid}", f"course:{code}", rel="TEACHES")
        g.add_edge(f"course:{code}", f"dept:{dept}", rel="OFFERED_BY")
    for pid, name, dept in query("SELECT programme_id, name, dept_id FROM uni.programmes"):
        g.add_node(f"prog:{pid}", label=name, type="programme")
        g.add_edge(f"dept:{dept}", f"prog:{pid}", rel="OFFERS")
    by_name = {d["label"]: n for n, d in g.nodes(data=True) if d["type"] == "faculty"}
    for doc_id, title, doc_type, meta in query("SELECT doc_id, title, doc_type, metadata FROM rag.documents WHERE doc_type <> 'entity_card'"):
        g.add_node(f"doc:{doc_id}", label=title, type=doc_type)
        for author in (meta or {}).get("authors", []):
            if author in by_name:
                g.add_edge(by_name[author], f"doc:{doc_id}", rel="AUTHORED")
    for sid, name in query("SELECT scholarship_id, name FROM uni.scholarships"):
        g.add_node(f"sch:{sid}", label=name, type="scholarship")
        if g.has_node("doc:scholarship-policy-2026"):
            g.add_edge(f"sch:{sid}", "doc:scholarship-policy-2026", rel="DEFINED_IN")
    return g


def _fact(g, u, v, rel) -> str:
    return f"{g.nodes[u]['label']} —{rel}→ {g.nodes[v]['label']}"


def graph_facts(ents: Entities, doc_ids: list[str], max_facts: int = 12) -> dict:
    """Seeds = entities in the question + research docs that were retrieved; expand 2 hops."""
    g = get_graph()
    seeds = [f"course:{c}" for c in ents.course_codes] + [f"fac:{f}" for f in ents.faculty] \
        + [f"sch:{s}" for s in ents.scholarships] + [f"doc:{d}" for d in doc_ids if d.startswith("research-")]
    seeds = [s for s in dict.fromkeys(seeds) if g.has_node(s)]
    facts, seen = [], set()
    frontier = seeds
    for _hop in range(2):
        nxt = []
        for n in frontier:
            for u, v, d in list(g.out_edges(n, data=True)) + list(g.in_edges(n, data=True)):
                key = (u, v, d["rel"])
                if key in seen or d["rel"] in ("OFFERS", "MEMBER_OF") and _hop > 0:
                    continue
                seen.add(key)
                facts.append(_fact(g, u, v, d["rel"]))
                nxt.append(v if u == n else u)
        frontier = [n for n in nxt if g.nodes[n]["type"] in ("faculty", "course", "research")]
    return {"seeds": [g.nodes[s]["label"] for s in seeds], "facts": facts[:max_facts],
            "nodes": g.number_of_nodes(), "edges": g.number_of_edges()}
