"""Ingestion pipeline:  python -m app.ingestion.run
PDFs (manifest) + entity cards + schema catalog -> embeddings -> rag.* tables."""
from __future__ import annotations

import json
import time
from pathlib import Path

from psycopg.types.json import Jsonb

from ..config import DOCS_DIR
from ..db import admin_connect
from ..embeddings import embed_passages
from .chunker import Chunk, chunk_elements
from .pdf_parser import parse_pdf
from .schema_mapping import entity_cards, schema_catalog


def store(doc: dict, chunks: list[Chunk]) -> int:
    if not chunks:
        return 0
    vecs = embed_passages([c.embed_text(doc["title"]) for c in chunks])
    meta = {k: v for k, v in doc.items() if k not in ("doc_id", "title", "doc_type", "dept", "year", "file", "source")}
    with admin_connect() as conn:
        with conn.transaction():
            conn.execute("DELETE FROM rag.documents WHERE doc_id=%s", (doc["doc_id"],))
            conn.execute("INSERT INTO rag.documents (doc_id,title,doc_type,dept_id,year,source,metadata) "
                         "VALUES (%s,%s,%s,%s,%s,%s,%s)",
                         (doc["doc_id"], doc["title"], doc["doc_type"], doc.get("dept"), doc.get("year"),
                          doc.get("file") or doc.get("source"), Jsonb(meta)))
            with conn.cursor() as cur:
                cur.executemany(
                    "INSERT INTO rag.chunks (chunk_id,doc_id,page,section,chunk_type,content,metadata,embedding) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                    [(c.chunk_id, c.doc_id, c.page, c.section, c.chunk_type, c.content, Jsonb(c.metadata), v)
                     for c, v in zip(chunks, vecs)])
    return len(chunks)


def ingest_pdf(path: Path, doc: dict) -> int:
    return store(doc, chunk_elements(doc["doc_id"], parse_pdf(path)))


def ingest_schema_catalog() -> int:
    cat = schema_catalog()
    vecs = embed_passages([f"{t}: {d}" for t, d, _ in cat])
    with admin_connect() as conn:
        with conn.transaction():
            conn.execute("DELETE FROM rag.schema_docs")
            with conn.cursor() as cur:
                cur.executemany("INSERT INTO rag.schema_docs VALUES (%s,%s,%s,%s)",
                                [(t, d, ddl, v) for (t, d, ddl), v in zip(cat, vecs)])
    return len(cat)


def main() -> None:
    t0 = time.time()
    manifest = json.loads((DOCS_DIR / "manifest.json").read_text(encoding="utf-8"))
    for doc in manifest:
        n = ingest_pdf(DOCS_DIR / doc["file"], doc)
        print(f"  pdf   {doc['doc_id']:<32} {n:>3} chunks")
    for doc, chunks in entity_cards():
        print(f"  cards {doc['doc_id']:<32} {store(doc, chunks):>3} chunks")
    print(f"  schema catalog: {ingest_schema_catalog()} tables")
    print(f"Done in {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
