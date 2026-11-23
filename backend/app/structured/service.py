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


SQL_SYSTEM = """You translate questions about the university into ONE PostgreSQL SELECT query.
Rules: use only the tables given (schema uni); never modify data; the current term is 'Fall-2026';
outstanding fee balance = SUM(fee_ledger.amount); prefer explicit JOINs and readable column aliases;
add ORDER BY for rankings; return only the SQL inside a ```sql block.
Join guidance: a student's current courses = enrolments (term='Fall-2026', status='enrolled') JOIN courses
(credits, title); grades = enrolments with status='completed'; people can be found by first_name/last_name.
Tables are listed most relevant first."""


def _extract_sql(text: str) -> str:
    m = re.search(r"```(?:sql)?\s*(.+?)```", text, re.S | re.I)
    return (m.group(1) if m else text).strip()


def llm_text_to_sql(question: str, llm: LLM, trace: list, ents: Entities | None = None) -> tuple[str | None, list[str], str]:
    # Schema linking ranks tables by relevance. The schema is small (10 tables), so every table is still sent,
    # most relevant first: an audit case ("credits Aarav Sharma is taking") failed when linking dropped
    # `enrolments` and the model answered from fee_ledger.
    linked = link_schema(question)
    all_rows = query("SELECT table_name, description, ddl FROM rag.schema_docs")
    linked += [r for r in all_rows if r[0] not in {t for t, _, _ in linked}]
    schema = "\n".join(f"-- {d}\n{ddl}" for _, d, ddl in linked)
    hints = ""
    if ents and (ents.student_ids or ents.course_codes):  # resolved identifiers, so the model filters on the right record
        hints = "\nResolved identifiers (use exactly): " + ", ".join(
            [f"student_id = '{x}'" for x in ents.student_ids] + [f"course_code = '{x}'" for x in ents.course_codes])
    user = f"Schema:\n{schema}\n{hints}\nQuestion: {question}"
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


def resolve_students(ids: list[str]) -> tuple[list[str], list[str]]:
    """Entity resolution: which of the student IDs mentioned in the question exist."""
    if not ids:
        return [], []
    rows = run_readonly("SELECT student_id FROM students WHERE student_id = ANY(%(ids)s)", {"ids": ids})["rows"]
    found = sorted(r[0] for r in rows)
    return found, sorted(set(ids) - set(found))


def _run_templates(matches, trace: list, start: int = 1, step: str = "sql_templates") -> list[SqlEvidence]:
    out = []
    for i, (tpl, params) in enumerate(matches, start=start):
        res = run_readonly(tpl.sql, params)
        out.append(SqlEvidence(f"S{i}", "template", tpl.id, _render(tpl.sql, params), res["columns"], res["rows"],
                               res["row_count"], res["ms"], text=table_to_text(res["columns"], res["rows"])))
    trace.append({"step": step, "matched": [t.id for t, _ in matches]})
    return out


def _guard_records(ev: list[SqlEvidence], ents: Entities, trace: list) -> list[SqlEvidence]:
    """Correct-record guard: if the question names students, rows about any other student are dropped."""
    if not ents.student_ids:
        return ev
    allowed = set(ents.student_ids)
    for e in ev:
        # only for queries that select a specific student; comparison queries legitimately return other students
        targets_student = re.search(r"student_id\s*(=|IN\b|=\s*ANY)", e.sql, re.I)
        if "student_id" in e.columns and targets_student:
            k = e.columns.index("student_id")
            kept = [r for r in e.rows if r[k] in allowed]
            if len(kept) != len(e.rows):
                trace.append({"step": "record_guard", "evidence": e.id, "dropped_rows": len(e.rows) - len(kept)})
                e.rows, e.row_count = kept, len(kept)
                e.text = table_to_text(e.columns, kept)
    return ev


def retrieve_structured(question: str, ents: Entities, llm: LLM, trace: list) -> list[SqlEvidence]:
    """1) Templates whose intent keywords match an entity question (student / course): exact, parameterised.
    2) With an LLM: anything not covered by a matching template (open aggregates, unusual student fields)
       goes to schema-linked Text-to-SQL, with the resolved IDs as hints.
    3) Fallbacks: the entity's default template (e.g. student profile) or aggregate templates."""
    matches =match_templates(question, ents, include_aggregates=not llm.available,
                              default_entity=not llm.available)
    out = _run_templates(matches, trace)
    if out and not any(e.row_count for e in out) and llm.available:
        trace.append({"step": "sql_templates_empty", "note": "matched template returned no rows; trying LLM SQL"})
        out = []
    if not out and llm.available:
        sql, tables, err = llm_text_to_sql(question, llm, trace, ents)
        if sql:
            try:
                res = run_readonly(sql)
                out.append(SqlEvidence("S1", "llm", "text_to_sql", sql, res["columns"], res["rows"], res["row_count"],
                                       res["ms"], tables, table_to_text(res["columns"], res["rows"])))
            except Exception as e:  # DB-level rejection is reported, never raised to the user
                trace.append({"step": "sql_execution", "ok": False, "error": str(e).splitlines()[0]})
    if (not out or not any(e.row_count for e in out)) and llm.available:
        fallback = match_templates(question, ents)  # default entity template / aggregate templates
        if fallback:
            out = _run_templates(fallback, trace, step="sql_template_fallback")
    return _guard_records(out, ents, trace)


def _render(sql: str, params: dict) -> str:
    for k, v in params.items():
        sql = sql.replace(f"%({k})s", f"'{v}'")
    return sql
