"""FastAPI service:  uvicorn app.api.main:app --reload --port 8000  (run from backend/)"""
from __future__ import annotations

import logging
import re
import shutil
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from ..config import UPLOAD_DIR
from ..db import query
from ..llm.provider import get_llm
from ..pipeline.graph import build_graph, run

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("api")


@asynccontextmanager
async def lifespan(_: FastAPI):
    t0 = time.time()
    try:  # warm everything so the first demo question is fast (embedding model, router, graph, DB)
        from ..graph_kg.knowledge_graph import get_graph
        from ..routing.router import get_router
        query("SELECT 1")
        get_router()
        get_graph()
        log.info("Warm-up complete in %.1fs (LLM: %s)", time.time() - t0, get_llm().name)
    except Exception as e:  # keep the API up; /api/health reports the problem
        log.error("Warm-up failed: %s", e)
    yield


app = FastAPI(title="Halvorsen University Intelligence API", version="1.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_methods=["*"], allow_headers=["*"])


class AskRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=600)
    provider: str | None = Field(None, description="override: groq | gemini | mock")


@app.post("/api/ask")
def ask(req: AskRequest) -> dict:
    if req.provider and req.provider not in ("groq", "gemini", "mock"):
        raise HTTPException(400, "provider must be groq, gemini or mock")
    try:
        return run(req.question, req.provider)
    except Exception as e:
        log.exception("ask failed")
        raise HTTPException(500, f"Pipeline error: {type(e).__name__}") from e


@app.get("/api/health")
def health() -> dict:
    out = {"llm": get_llm().name, "llm_available": get_llm().available}
    try:
        counts = query("SELECT (SELECT count(*) FROM uni.students), (SELECT count(*) FROM rag.documents), "
                       "(SELECT count(*) FROM rag.chunks)")[0]
        out.update(status="ok", students=counts[0], documents=counts[1], chunks=counts[2])
    except Exception as e:
        out.update(status="degraded", error=type(e).__name__)
    return out


@app.get("/api/documents")
def documents() -> list[dict]:
    rows = query("SELECT d.doc_id, d.title, d.doc_type, d.dept_id, d.year, count(c.chunk_id), "
                 "count(c.chunk_id) FILTER (WHERE c.chunk_type='table') FROM rag.documents d "
                 "LEFT JOIN rag.chunks c USING (doc_id) GROUP BY d.doc_id ORDER BY d.doc_type, d.title")
    return [dict(doc_id=r[0], title=r[1], doc_type=r[2], dept=r[3], year=r[4], chunks=r[5], table_chunks=r[6])
            for r in rows]


@app.post("/api/documents/upload")
def upload(file: UploadFile = File(...)) -> dict:
    if not (file.filename or "").lower().endswith(".pdf"):
        raise HTTPException(400, "Only PDF files are supported")
    from ..ingestion.run import ingest_pdf
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", "-", file.filename.lower().rsplit(".", 1)[0]).strip("-")[:60] or "upload"
    path = UPLOAD_DIR / f"{slug}.pdf"
    with path.open("wb") as f:
        shutil.copyfileobj(file.file, f)
    n = ingest_pdf(path, {"doc_id": f"upload-{slug}", "title": file.filename, "doc_type": "uploaded",
                          "dept": None, "year": None, "file": path.name})
    return {"doc_id": f"upload-{slug}", "chunks": n}


@app.get("/api/schema")
def schema() -> list[dict]:
    return [dict(table=r[0], description=r[1], ddl=r[2])
            for r in query("SELECT table_name, description, ddl FROM rag.schema_docs ORDER BY table_name")]


@app.get("/api/pipeline/mermaid")
def pipeline_mermaid() -> dict:
    return {"mermaid": build_graph(get_llm()).get_graph().draw_mermaid()}
