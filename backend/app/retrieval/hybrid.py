"""Hybrid retrieval: pgvector dense search + Postgres full-text search, fused with
Reciprocal Rank Fusion. Both legs share the same metadata filters."""
from __future__ import annotations

import re
import time
from dataclasses import asdict, dataclass

import numpy as np

from ..config import settings
from ..db import query
from ..embeddings import embed_query

STOP = set("""a an the of to in on for and or is are was were be been what which who whom whose how when where why
does do did can could should would will i me my we our you your it its this that these those there their with
about as at by from into than then any all please tell show give list much many
use used using get make need may also there here if my his her they them student students""".split())
# generic verbs / pronouns produce single-term OR matches with no topical signal (found in the retrieval audit:
# "use" matched "using secure aggregation" in an unrelated research paper)


@dataclass
class Hit:
    chunk_id: str
    doc_id: str
    title: str
    doc_type: str
    page: int
    section: str
    chunk_type: str
    content: str
    metadata: dict
    dense_rank: int | None = None
    dense_sim: float | None = None
    kw_rank: int | None = None
    kw_score: float | None = None
    rrf: float = 0.0

    def to_dict(self) -> dict:
        return asdict(self)


_COLS = "c.chunk_id, c.doc_id, d.title, d.doc_type, c.page, c.section, c.chunk_type, c.content, c.metadata"


def _where(filters: dict | None) -> tuple[str, list]:
    clauses, params = [], []
    f = filters or {}
    if f.get("doc_types"):
        clauses.append("d.doc_type = ANY(%s)")
        params.append(list(f["doc_types"]))
    if f.get("exclude_doc_types"):
        clauses.append("NOT (d.doc_type = ANY(%s))")
        params.append(list(f["exclude_doc_types"]))
    if f.get("dept"):
        clauses.append("(d.dept_id = %s OR d.dept_id IS NULL)")
        params.append(f["dept"])
    if f.get("doc_ids"):
        clauses.append("c.doc_id = ANY(%s)")
        params.append(list(f["doc_ids"]))
    return (" AND ".join(clauses) or "TRUE"), params


def dense_search(qvec: np.ndarray, k: int, filters: dict | None = None) -> list[tuple]:
    w, p = _where(filters)
    return query(f"SELECT {_COLS}, 1 - (c.embedding <=> %s) AS sim FROM rag.chunks c "
                 f"JOIN rag.documents d USING (doc_id) WHERE {w} ORDER BY c.embedding <=> %s LIMIT %s",
                 [qvec, *p, qvec, k])


def keyword_query(text: str) -> str:
    words = [w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP and len(w) > 1]
    return " | ".join(dict.fromkeys(words))  # OR semantics; ranking rewards matching more terms


def keyword_search(text: str, k: int, filters: dict | None = None) -> list[tuple]:
    tsq = keyword_query(text)
    if not tsq:
        return []
    w, p = _where(filters)
    return query(f"SELECT {_COLS}, ts_rank_cd(c.tsv, q, 32) AS score FROM rag.chunks c "
                 f"JOIN rag.documents d USING (doc_id), to_tsquery('english', %s) q "
                 f"WHERE c.tsv @@ q AND {w} ORDER BY score DESC LIMIT %s", [tsq, *p, k])


def rrf_fuse(ranked_lists: list[list[str]], k: int) -> dict[str, float]:
    """Reciprocal Rank Fusion: score(d) = sum over lists of 1 / (k + rank_d). Rank-based, so the very
    different scales of cosine similarity and ts_rank_cd never need normalising."""
    scores: dict[str, float] = {}
    for ranked in ranked_lists:
        for rank, doc in enumerate(ranked, start=1):
            scores[doc] = scores.get(doc, 0.0) + 1.0 / (k + rank)
    return scores


def hybrid_search(text: str, k: int | None = None, filters: dict | None = None,
                  qvec: np.ndarray | None = None, mode: str = "hybrid") -> tuple[list[Hit], dict]:
    """mode: hybrid | dense | keyword (the latter two are used for ablation in eval)."""
    k = k or settings.top_k
    pool = k * 3
    t0 = time.perf_counter()
    hits: dict[str, Hit] = {}
    if mode in ("hybrid", "dense"):
        qvec = qvec if qvec is not None else embed_query(text)
        for rank, r in enumerate(dense_search(qvec, pool, filters), start=1):
            h = hits.setdefault(r[0], Hit(*r[:9]))
            h.dense_rank, h.dense_sim = rank, round(float(r[9]), 4)
    t1 = time.perf_counter()
    if mode in ("hybrid", "keyword"):
        for rank, r in enumerate(keyword_search(text, pool, filters), start=1):
            h = hits.setdefault(r[0], Hit(*r[:9]))
            h.kw_rank, h.kw_score = rank, round(float(r[9]), 4)
    by_rank = lambda attr: [h.chunk_id for h in sorted((h for h in hits.values() if getattr(h, attr)),  # noqa: E731
                                                       key=lambda h: getattr(h, attr))]
    fused = rrf_fuse([by_rank("dense_rank"), by_rank("kw_rank")], settings.rrf_k)
    for cid, score in fused.items():
        hits[cid].rrf = score
    ranked = sorted(hits.values(), key=lambda h: h.rrf, reverse=True)[:k]
    sims = [h.dense_sim for h in ranked if h.dense_sim is not None]
    stats = {
        "mode": mode, "filters": filters or {}, "candidates": len(hits),
        "max_dense_sim": max(sims) if sims else 0.0,
        "dense_ms": round((t1 - t0) * 1000, 1), "keyword_ms": round((time.perf_counter() - t1) * 1000, 1),
    }
    return ranked, stats
