"""Structured retrieval: templates first (exact, LLM-free), schema-linked LLM Text-to-SQL for the
long tail, every query validated and executed read-only, results serialised with table-to-text."""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field

from ..db import query, run_readonly
from ..embeddings import embed_query
from ..llm.provider import LLM
from ..routing.entities import Entities
from .templates import match_templates
from .validator import validate_sql

FK_CLOSURE = {
    "enrolments": ["students", "courses"], "fee_ledger": ["students"], "scholarship_awards": ["students", "scholarships"],
    "timetable": ["courses"], "courses": ["faculty", "departments"], "students": ["programmes", "departments"],
}


@dataclass
class SqlEvidence:
    id: str
    source: str               # template | llm
    intent: str
    sql: str
    columns: list[str]
    rows: list[list]
    row_count: int
    ms: float
    tables: list[str] = field(default_factory=list)
    text: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


def _fmt(v) -> str:
    if isinstance(v, float):
        return f"{v:,.2f}"
    return "—" if v is None else str(v)


def table_to_text(columns: list[str], rows: list[list], max_rows: int = 25) -> str:
    """Tabular RAG serialisation: single row -> key/value facts, many rows -> markdown table."""
    if not rows:
        return "The query returned no rows."
    if len(rows) == 1:
        return "; ".join(f"{c}: {_fmt(v)}" for c, v in zip(columns, rows[0]))
    head = "| " + " | ".join(columns) + " |\n|" + "---|" * len(columns)
    body = "\n".join("| " + " | ".join(_fmt(v) for v in r) + " |" for r in rows[:max_rows])
    more = f"\n({len(rows)} rows total; first {max_rows} shown)" if len(rows) > max_rows else f"\n({len(rows)} rows)"
    return f"{head}\n{body}{more}"


def link_schema(question: str, k: int = 3) -> list[tuple[str, str, str]]:
    """Schema linking: top-k tables by embedding similarity + their FK neighbours."""
    rows = query("SELECT table_name, description, ddl FROM rag.schema_docs ORDER BY embedding <=> %s LIMIT %s",
                 [embed_query(question), k])
    names = [r[0] for r in rows]
    for t in list(names):
        names += [n for n in FK_CLOSURE.get(t, []) if n not in names]
    all_rows = {r[0]: r for r in query("SELECT table_name, description, ddl FROM rag.schema_docs")}
    return [all_rows[n] for n in names if n in all_rows]


SQL_SYSTEM = """You translate questions about Halvorsen University into ONE PostgreSQL SELECT query.
Rules: use only the tables given (schema uni); never modify data; the current term is 'Fall-2026';
outstanding fee balance = SUM(fee_ledger.amount); prefer explicit JOINs and readable column aliases;
add ORDER BY for rankings; return only the SQL inside a ```sql block."""


def _extract_sql(text: str) -> str:
    m = re.search(r"```(?:sql)?\s*(.+?)```", text, re.S | re.I)
    return (m.group(1) if m else text).strip()


def llm_text_to_sql(question: str, llm: LLM, trace: list) -> tuple[str | None, list[str], str]:
    linked = link_schema(question)
    schema = "\n".join(f"-- {d}\n{ddl}" for _, d, ddl in linked)
    user = f"Schema:\n{schema}\n\nQuestion: {question}"
    trace.append({"step": "schema_linking", "tables": [t for t, _, _ in linked]})
    error = ""
    for attempt in range(2):  # generate, then one self-repair using the validator error
        msg = user if not error else f"{user}\n\nYour previous SQL was rejected: {error}\nFix it."
        try:
            sql = _extract_sql(llm.complete(SQL_SYSTEM, msg))
        except Exception as e:
            trace.append({"step": "text_to_sql", "ok": False, "error": f"LLM error: {type(e).__name__}"})
            return None, [], "LLM unavailable"
        v = validate_sql(sql)
        trace.append({"step": "sql_validation", "attempt": attempt + 1, "ok": v.ok, "error": v.error})
        if v.ok:
            return v.sql, v.tables, ""
        error = v.error
    return None, [], error


def retrieve_structured(question: str, ents: Entities, llm: LLM, trace: list) -> list[SqlEvidence]:
    """Entity-specific intents (student / course) always use exact templates. Open aggregate questions go
    to schema-linked LLM Text-to-SQL first; aggregate templates are the offline / failure fallback."""
    out: list[SqlEvidence] = []
    matches = match_templates(question, ents, include_aggregates=not llm.available)
    for i, (tpl, params) in enumerate(matches, start=1):
        res = run_readonly(tpl.sql, params)
        out.append(SqlEvidence(f"S{i}", "template", tpl.id, _render(tpl.sql, params), res["columns"], res["rows"],
                               res["row_count"], res["ms"], text=table_to_text(res["columns"], res["rows"])))
    trace.append({"step": "sql_templates", "matched": [t.id for t, _ in matches]})
    if not out and llm.available:
        sql, tables, err = llm_text_to_sql(question, llm, trace)
        if sql:
            try:
                res = run_readonly(sql)
                out.append(SqlEvidence("S1", "llm", "text_to_sql", sql, res["columns"], res["rows"], res["row_count"],
                                       res["ms"], tables, table_to_text(res["columns"], res["rows"])))
            except Exception as e:  # DB-level rejection is reported, never raised to the user
                trace.append({"step": "sql_execution", "ok": False, "error": str(e).splitlines()[0]})
    if not out and llm.available:  # LLM path failed or empty -> deterministic aggregate templates
        for i, (tpl, params) in enumerate(match_templates(question, ents), start=1):
            res = run_readonly(tpl.sql, params)
            out.append(SqlEvidence(f"S{i}", "template", tpl.id, _render(tpl.sql, params), res["columns"], res["rows"],
                                   res["row_count"], res["ms"], text=table_to_text(res["columns"], res["rows"])))
            trace.append({"step": "sql_template_fallback", "template": tpl.id})
    return out


def _render(sql: str, params: dict) -> str:
    for k, v in params.items():
        sql = sql.replace(f"%({k})s", f"'{v}'")
    return sql
