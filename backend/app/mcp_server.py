"""MCP server exposing the university connectors as read-only tools (Model Context Protocol, SDK v2).

Run (stdio):   python -m app.mcp_server          (from backend/)
Inspect:       npx @modelcontextprotocol/inspector ../.venv/Scripts/python -m app.mcp_server
Claude Desktop: see docs/DEMO_GUIDE.md for the config snippet."""
from __future__ import annotations

from mcp.server.mcpserver import MCPServer

from .pipeline.graph import run
from .retrieval.hybrid import hybrid_search
from .routing.entities import extract
from .structured.service import retrieve_structured
from .llm.provider import get_llm

server = MCPServer(
    name="halvorsen-university",
    instructions="Read-only access to Halvorsen University records (Postgres) and documents (pgvector). "
                 "Use ask_university for full grounded answers; the other tools return raw evidence.",
)


@server.tool(description="Answer a question about the university with the full hybrid RAG pipeline "
                         "(routing, SQL + document retrieval, evidence grading, grounded generation).")
def ask_university(question: str) -> dict:
    r = run(question)
    return {"answer": r["answer"], "route": r["route"], "grounded": r["grounded"], "abstained": r["abstained"],
            "citations": [{k: s.get(k) for k in ("id", "type", "title", "page", "section", "sql", "intent")}
                          for s in r["sources"] if s.get("cited")]}


@server.tool(description="Hybrid (dense + keyword, RRF) search over university policies, handbook, research "
                         "papers and schema-mapped entity cards. doc_type: handbook | policy | research | entity_card.")
def search_documents(query: str, doc_type: str | None = None, k: int = 5) -> list[dict]:
    hits, _ = hybrid_search(query, k=min(k, 10), filters={"doc_types": [doc_type]} if doc_type else None)
    return [{"doc_id": h.doc_id, "title": h.title, "page": h.page, "section": h.section, "content": h.content,
             "dense_sim": h.dense_sim, "rrf": round(h.rrf, 4)} for h in hits]


@server.tool(description="Query structured student/course/fee data in natural language. Runs validated, "
                         "read-only SQL and returns the SQL with its rows.")
def query_university_data(question: str) -> list[dict]:
    ev = retrieve_structured(question, extract(question), get_llm(), [])
    return [{"sql": e.sql, "origin": e.source, "columns": e.columns, "rows": e.rows[:50]} for e in ev]


if __name__ == "__main__":
    server.run("stdio")
