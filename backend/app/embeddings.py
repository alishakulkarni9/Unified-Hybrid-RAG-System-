"""Sentence-Transformers embedder (bge-small, CPU). Loaded once, normalised vectors."""
from __future__ import annotations

from functools import lru_cache

import numpy as np

from .config import settings

# bge models expect this instruction on queries (not on passages)
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "


@lru_cache(maxsize=1)
def _model():
    from sentence_transformers import SentenceTransformer
    try:  # use the local cache first: no network round-trips at startup / during a demo
        return SentenceTransformer(settings.embedding_model, device="cpu", local_files_only=True)
    except Exception:  # first run: download once
        return SentenceTransformer(settings.embedding_model, device="cpu")


def embed_passages(texts: list[str]) -> np.ndarray:
    return _model().encode(texts, batch_size=32, normalize_embeddings=True, show_progress_bar=False)


def embed_query(text: str) -> np.ndarray:
    return _model().encode(QUERY_PREFIX + text, normalize_embeddings=True, show_progress_bar=False)


def embed_queries(texts: list[str]) -> np.ndarray:
    return _model().encode([QUERY_PREFIX + t for t in texts], normalize_embeddings=True, show_progress_bar=False)
