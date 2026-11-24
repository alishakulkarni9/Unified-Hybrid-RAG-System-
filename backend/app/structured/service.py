"""Structured retrieval.
LLM available  -> dynamic Text-to-SQL (text_to_sql.py) is the primary path for every structured question;
                  fixed templates are only a fail-soft fallback when the LLM fails or cannot produce valid SQL.
LLM_PROVIDER=mock -> deterministic parameterised templates (offline mode, tests).
Every query is validated and executed read-only; results are serialised with table-to-text."""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field

from ..db import run_readonly
from ..llm.provider import LLM
from ..routing.entities import Entities
from .templates import match_templates
from .text_to_sql import TextToSqlResult, text_to_sql
from .validator import outer_student_filter


@dataclass
class SqlEvidence:
    id: str
    source: str               # llm | template | template_fallback
    intent: str
    sql: str
    columns: list[str]
    rows: list[list]
    row_count: int
    ms: float
    tables: list[str] = field(default_factory=list)
    text: str = ""
    assumptions: list[str] = field(default_factory=list)
    attempts: list[dict] = field(default_factory=list)
    plan_cost: float | None = None
    join_paths: list[str] = field(default_factory=list)
    linked: dict = field(default_factory=dict)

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


def resolve_students(ids: list[str]) -> tuple[list[str], list[str]]:
    """Entity resolution: which of the student IDs mentioned in the question exist."""
    if not ids:
        return [], []
    rows = run_readonly("SELECT student_id FROM students WHERE student_id = ANY(%(ids)s)", {"ids": ids})["rows"]
    found = sorted(r[0] for r in rows)
    return found, sorted(set(ids) - set(found))


def _run_templates(matches, trace: list, start: int = 1, step: str = "sql_templates",
                   source: str = "template") -> list[SqlEvidence]:
    out = []
    for i, (tpl, params) in enumerate(matches, start=start):
        res = run_readonly(tpl.sql, params)
        out.append(SqlEvidence(f"S{i}", source, tpl.id, _render(tpl.sql, params), res["columns"], res["rows"],
                               res["row_count"], res["ms"], text=table_to_text(res["columns"], res["rows"])))
    trace.append({"step": step, "matched": [t.id for t, _ in matches]})
    return out


# Complete record sheet for the students named in a hybrid (record + policy) question. A policy check needs ALL of
# the record's facts; an LLM choosing columns varies run to run (one run fetched CGPA but not the overdue balance,
# so the verdict became "cannot verify"). This is record retrieval over the governed views, not an answer.
RECORD_SQL = """SELECT s.student_id, s.first_name || ' ' || s.last_name AS student_name, p.name AS programme,
  p.level AS programme_level, d.name AS department, s.year_of_study, s.status, s.study_mode, s.cgpa,{income}
  f.outstanding_balance, f.overdue_balance, f.days_overdue, f.current_term_due_date, f.as_of_date,
  f.current_term_tuition, f.current_term_balance, l.current_courses, l.current_credits, l.avg_attendance_pct,
  COALESCE((SELECT string_agg(sc.name || ' (' || a.status || ')', ', ') FROM uni.scholarship_awards a
            JOIN uni.scholarships sc ON sc.scholarship_id = a.scholarship_id WHERE a.student_id = s.student_id),
           'none') AS scholarships_held
FROM uni.students s JOIN uni.programmes p ON p.programme_id = s.programme_id
JOIN uni.departments d ON d.dept_id = s.dept_id
JOIN uni.v_student_fee_status f ON f.student_id = s.student_id
JOIN uni.v_student_current_load l ON l.student_id = s.student_id
WHERE s.student_id = ANY(%(ids)s) ORDER BY s.student_id"""
INCOME_Q = re.compile(r"income|need|grant|access|financial|hardship|bursar", re.I)


def _record_sheet(question: str, ents: Entities, trace: list) -> SqlEvidence:
    sql = RECORD_SQL.format(income=" s.household_income," if INCOME_Q.search(question) or "SCH-ACCESS" in ents.scholarships else "")
    res = run_readonly(sql, {"ids": ents.student_ids})
    trace.append({"step": "student_record", "students": ents.student_ids, "rows": res["row_count"]})
    rendered = sql.replace("%(ids)s", "ARRAY[" + ", ".join(f"'{x}'" for x in ents.student_ids) + "]")
    return SqlEvidence("S1", "record", "student_record", rendered, res["columns"], res["rows"], res["row_count"],
                       res["ms"], ["students", "programmes", "departments", "v_student_fee_status",
                                   "v_student_current_load", "scholarship_awards"],
                       "Complete student record (all facts a policy may test):\n" + table_to_text(res["columns"], res["rows"]))


ENTITY_KEYS = ("student_id", "faculty_id", "course_code", "dept_id", "programme_id", "scholarship_id")


def _distinct_counts(columns: list[str], rows: list[list]) -> dict[str, int]:
    """Distinct entity counts for key columns, reported only when rows repeat entities (row count != distinct)."""
    out = {}
    for c in ENTITY_KEYS:
        if c in columns and rows:
            n = len({r[columns.index(c)] for r in rows})
            if n != len(rows):
                out[c] = n
    return out


def _from_llm(r: TextToSqlResult) -> SqlEvidence:
    head = f"Query intent: {r.intent}\n" if r.intent else ""
    if r.assumptions:
        head += "Assumptions: " + "; ".join(r.assumptions) + "\n"
    distinct = _distinct_counts(r.columns, r.rows)
    if distinct:   # computed by code, so counts of people/courses never confuse rows with entities
        head += "Distinct counts in the result: " + "; ".join(f"{n} distinct {c}" for c, n in distinct.items()) + "\n"
    if r.row_count > 10:   # long lists made smaller models loop; the full table is shown in the evidence inspector
        head += (f"Result size: {r.row_count} rows. Use the distinct counts above (not the row count) when stating how "
                 "many people/courses match. List at most 10; the full table is in the evidence panel.\n")
    return SqlEvidence("S1", "llm", "text_to_sql", r.sql, r.columns, r.rows, r.row_count, r.ms, r.tables,
                       head + table_to_text(r.columns, r.rows), r.assumptions, r.attempts, r.plan_cost,
                       r.join_paths, r.linked)


def _guard_records(ev: list[SqlEvidence], ents: Entities, trace: list) -> list[SqlEvidence]:
    """Correct-record guard: if the question names students, rows about any other student are dropped."""
    if not ents.student_ids:
        return ev
    allowed = set(ents.student_ids)
    for e in ev:
        # only for queries that select a specific student in the OUTER query; comparison queries
        # ('higher CGPA than HU2023-0142') legitimately return other students
        if e.source == "llm":
            targets_student = outer_student_filter(e.sql)
        else:
            targets_student = re.search(r"student_id\s*(=|IN\b|=\s*ANY)", e.sql, re.I)
        if "student_id" in e.columns and targets_student:
            k = e.columns.index("student_id")
            kept = [r for r in e.rows if r[k] in allowed]
            if len(kept) != len(e.rows):
                trace.append({"step": "record_guard", "evidence": e.id, "dropped_rows": len(e.rows) - len(kept)})
                e.rows, e.row_count = kept, len(kept)
                e.text = table_to_text(e.columns, kept)
    return ev


def retrieve_structured(question: str, ents: Entities, llm: LLM, trace: list, hybrid: bool = False) -> list[SqlEvidence]:
    """With an LLM: dynamic Text-to-SQL first (schema context + value linking + validation + bounded repair).
    Templates run only when the LLM call fails or no valid SQL could be produced (fail-soft, labelled
    'template_fallback'). A model answer of "the schema cannot answer this" is respected (no template guess).
    Without an LLM (mock/offline): deterministic templates, as before."""
    if not llm.available:
        return _guard_records(_run_templates(match_templates(question, ents), trace), ents, trace)
    record = [_record_sheet(question, ents, trace)] if hybrid and ents.student_ids else []
    r = text_to_sql(question, ents, llm, trace, hybrid=hybrid)
    if r.ok:
        ev = _from_llm(r)
        ev.id = f"S{len(record) + 1}"
        return _guard_records(record + [ev], ents, trace)
    if record:   # the record sheet already covers the record half of a hybrid question
        trace.append({"step": "text_to_sql", "ok": False, "outcome": "record_sheet_only", "reason": r.reason})
        return _guard_records(record, ents, trace)
    if r.unanswerable:
        trace.append({"step": "text_to_sql", "ok": False, "outcome": "cannot_answer", "reason": r.reason})
        return []
    trace.append({"step": "text_to_sql", "ok": False, "outcome": "failed", "reason": r.reason})
    fallback = match_templates(question, ents)
    out = _run_templates(fallback, trace, step="sql_template_fallback", source="template_fallback") if fallback else []
    return _guard_records(out, ents, trace)


def _render(sql: str, params: dict) -> str:
    for k, v in params.items():
        sql = sql.replace(f"%({k})s", f"'{v}'")
    return sql
