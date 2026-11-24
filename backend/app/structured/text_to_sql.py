"""Dynamic LLM Text-to-SQL with bounded self-correction.

question
  -> value linking (mentions -> exact keys)            value_linking.py
  -> schema context (ranked tables, typed columns, PK/FK, real values, join paths, glossary)
  -> LLM (Groq) returns JSON {intent, tables, assumptions, sql}
  -> validator (AST: single SELECT, allowlist, functions, column existence, LIMIT)
  -> EXPLAIN cost guard
  -> read-only execution (role + READ ONLY txn + statement_timeout)
  -> checks: empty result, missing record keys (provenance)
  -> on any failure: feed the precise error back (at most settings.sql_max_repairs repairs)

Raw LLM output is never executed: every attempt passes the validator and the cost guard first."""
from __future__ import annotations

import json
import re
import time
from dataclasses import asdict, dataclass, field
from datetime import date

import sqlglot
from sqlglot import exp

from ..config import settings
from ..db import run_readonly
from ..llm.provider import LLM
from ..routing.entities import Entities
from .glossary import glossary_text
from .schema_context import describe, get_schema, join_paths, rank_tables
from .validator import validate_sql
from .value_linking import LinkedValues, link_values

# record tables whose rows must be identifiable in a non-aggregate result (so each row can be cited)
RECORD_KEYS = {"students": "student_id", "courses": "course_code", "faculty": "faculty_id",
               "v_student_fee_status": "student_id", "v_student_current_load": "student_id"}

SYSTEM = """You are a careful PostgreSQL analyst for a university database. Translate the user's question into ONE
read-only query (SELECT or WITH ... SELECT) over the schema provided.

Respond with ONLY a JSON object, no prose:
{"intent": "<one line: what the query computes>",
 "tables": ["<tables used>"],
 "assumptions": ["<every interpretive choice you made, e.g. which term, which population, tie handling>"],
 "sql": "<the query>"}
If the schema cannot answer the question, respond {"sql": null, "reason": "<what data is missing>"}.

Rules:
1. Use only the listed tables/views and columns (schema uni; the uni. prefix is optional). Never modify data.
2. Use resolved values EXACTLY as given; filter on keys (dept_id, student_id, ...) not on display names.
   Use the listed column values for categorical filters (e.g. status = 'active').
3. Follow the glossary definitions. Prefer the governed views for the metrics they define.
4. Joins, subqueries, CTEs, GROUP BY/HAVING, window functions and comparisons are all allowed.
   Compare against a specific record with a scalar subquery.
5. Return identifying columns for every listed record (student_id + student name, course_code + title,
   department name, ...) AND the columns used in filters/comparisons, so the result can be verified.
6. Rankings: ORDER BY the ranked measure. For "highest/lowest/top" questions return the top row(s),
   keeping ties (e.g. RANK() or a subquery on the max).
7. Do not add filters the question does not ask for; state any default you apply in "assumptions".
8. Select household_income only when the question is about income, financial need, or a grant / scholarship
   whose award_type is 'need' (need-based awards test household income).
9. Never encode an eligibility / policy verdict in SQL (no CASE ... AS eligible): the full criteria live in policy
   documents, not in the database. Return the facts; the verdict is made later against the policy text."""

HYBRID_CONTEXT = """CONTEXT: this question will be answered by combining your query result with policy documents.
Return the database FACTS about the named record(s) that a policy could test, not a verdict. For a student this
usually means: name, programme and its level, year_of_study, status, study_mode, cgpa, fee status from
v_student_fee_status (outstanding_balance, overdue_balance, days_overdue, current_term_tuition, current_term_due_date),
current_credits, and scholarships currently held (scholarship_awards, as a string_agg); household_income when the
question concerns income or a need-based award (scholarships.award_type = 'need'). For a course or scholarship:
its catalogue row (for a scholarship include award_type, min_cgpa, annual_amount)."""


@dataclass
class TextToSqlResult:
    ok: bool
    sql: str = ""
    intent: str = ""
    assumptions: list[str] = field(default_factory=list)
    tables: list[str] = field(default_factory=list)
    columns: list[str] = field(default_factory=list)
    rows: list[list] = field(default_factory=list)
    row_count: int = 0
    ms: float = 0.0
    plan_cost: float | None = None
    attempts: list[dict] = field(default_factory=list)
    schema_tables: list[str] = field(default_factory=list)
    join_paths: list[str] = field(default_factory=list)
    linked: dict = field(default_factory=dict)
    reason: str = ""            # failure or "cannot answer" explanation
    unanswerable: bool = False
    llm_error: bool = False

    def to_dict(self) -> dict:
        return asdict(self)


def parse_response(text: str) -> dict:
    """Extract the JSON plan; tolerate code fences or a bare ```sql block."""
    text = (text or "").strip()
    start = text.find("{")
    while start != -1:
        try:
            obj, _ = json.JSONDecoder().raw_decode(text[start:])
            if isinstance(obj, dict) and ("sql" in obj):
                return obj
        except json.JSONDecodeError:
            pass
        start = text.find("{", start + 1)
    m = re.search(r"```(?:sql)?\s*(.+?)```", text, re.S | re.I)
    sql = (m.group(1) if m else text).strip()
    return {"sql": sql if re.match(r"(?is)^\s*(select|with)\b", sql) else None,
            "reason": "" if sql else "empty response"}


def _norm(sql: str) -> str:
    return re.sub(r"\s+", " ", (sql or "").strip().rstrip(";")).lower()


def plan_cost(sql: str) -> float:
    res = run_readonly(f"EXPLAIN (FORMAT JSON) {sql}")
    plan = res["rows"][0][0]
    plan = json.loads(plan) if isinstance(plan, str) else plan
    node = plan[0]["Plan"]
    while node.get("Node Type") == "Limit" and node.get("Plans"):   # the enforced LIMIT hides the real work
        node = node["Plans"][0]
    return float(node["Total Cost"])


def missing_record_keys(sql: str, columns: list[str]) -> list[str]:
    """Provenance check (adapted from RAGFlow's 'missing source columns' repair): a non-aggregate result
    over record tables must expose the record key so every row can be traced back to its source."""
    try:
        tree = sqlglot.parse_one(sql, read="postgres")
    except Exception:  # noqa: BLE001
        return []
    if not isinstance(tree, exp.Select) or tree.args.get("group"):
        return []
    for proj in tree.expressions:
        if any(not a.find_ancestor(exp.Subquery, exp.Window) for a in proj.find_all(exp.AggFunc)):
            return []
    outer = [tree.args.get("from_") or tree.args.get("from")] + list(tree.args.get("joins") or [])  # sqlglot>=30: from_
    tables = [t for part in outer if part is not None for t in part.find_all(exp.Table) if not t.find_ancestor(exp.Subquery)]
    alias = {(t.alias_or_name or t.name).lower(): t.name.lower() for t in tables}
    # only tables whose columns are actually SELECTED are listed records; a table used only to join or filter
    # (e.g. courses between faculty and enrolments) must not force its key into the result
    listed: set[str] = set()
    for proj in tree.expressions:
        for c in proj.find_all(exp.Column):
            if c.table:
                listed.add(alias.get(c.table.lower(), c.table.lower()))
            elif len(alias) == 1:
                listed.update(alias.values())
        if isinstance(proj, exp.Star) or proj.find(exp.Star):
            listed.update(alias.values())
    cols = {c.lower() for c in columns}
    return sorted({RECORD_KEYS[n] for n in listed if n in RECORD_KEYS and RECORD_KEYS[n] not in cols})


SELF_DESCRIBED_CONTEXT = """CONTEXT: the user describes THEIR OWN situation in the question (e.g. year, programme, CGPA,
income) and did not identify a student record. Do NOT look up or filter on any individual student. Return the
CATALOGUE data that applies to the situation so it can be compared with the stated facts and the policy documents,
e.g. scholarships (name, award_type, min_cgpa, annual_amount, policy_section), programmes (level, annual_tuition),
courses (credits, level). Do not judge eligibility in SQL."""


def build_prompt(question: str, linked: LinkedValues, order: list[str], paths: list[str], hybrid: bool = False,
                 self_described: bool = False) -> str:
    context = SELF_DESCRIBED_CONTEXT if hybrid and self_described else HYBRID_CONTEXT if hybrid else ""
    return (f"Today's date: {date.today().isoformat()}. Current term: '{settings.current_term}'.\n\n"
            + (context + "\n\n" if context else "") +
            f"SCHEMA (most relevant first):\n{describe(order)}\n\n"
            f"SUGGESTED JOIN CONDITIONS (from foreign keys):\n" + ("\n".join(f"- {p}" for p in paths) or "- (none)") +
            f"\n\nGLOSSARY:\n{glossary_text()}\n\n"
            f"RESOLVED VALUES (use exactly):\n{linked.hints()}\n\n"
            f"QUESTION: {question}")


def text_to_sql(question: str, ents: Entities, llm: LLM, trace: list, hybrid: bool = False) -> TextToSqlResult:
    schema = get_schema()
    linked = link_values(question, ents)
    order = rank_tables(question, must=linked.tables)
    paths = join_paths(order[:4])
    res = TextToSqlResult(ok=False, schema_tables=order, join_paths=paths, linked=linked.to_dict())
    trace.append({"step": "schema_linking", "tables": order[:6], "linked_values": [lk.hint() for lk in linked.links],
                  "ambiguous": linked.ambiguous, "join_paths": paths})
    base = build_prompt(question, linked, order, paths, hybrid, self_described=not ents.student_ids)
    feedback = ""
    best: dict | None = None
    checked_empty = checked_keys = False
    prev_sql = ""

    for n in range(1, settings.sql_max_repairs + 2):
        t0 = time.perf_counter()
        att = {"attempt": n}
        try:
            plan = parse_response(llm.complete(SYSTEM, base + feedback))
        except Exception as e:  # noqa: BLE001 - provider outage / rate limit: caller falls back
            res.llm_error, res.reason = True, f"LLM error: {type(e).__name__}"
            att.update(outcome="llm_error", error=res.reason)
            res.attempts.append(att)
            trace.append({"step": "sql_attempt", **att})
            break
        sql = plan.get("sql")
        if not sql:
            res.unanswerable, res.reason = True, plan.get("reason") or "The database cannot answer this question."
            res.intent = plan.get("intent", "")
            att.update(outcome="cannot_answer", error=res.reason)
            res.attempts.append(att)
            trace.append({"step": "sql_attempt", **att})
            break
        att["sql"] = sql
        if best is not None and _norm(sql) == _norm(prev_sql):   # model confirmed its previous query
            att.update(outcome="confirmed", ms=round((time.perf_counter() - t0) * 1000, 1))
            res.attempts.append(att)
            trace.append({"step": "sql_attempt", **att})
            break
        prev_sql = sql
        v = validate_sql(sql, schema=schema.sqlglot_schema())
        problem = ""
        if not v.ok:
            att.update(outcome="validation_error", error=v.error)
            problem = f"The query was rejected by the SQL validator: {v.error}"
        else:
            try:
                cost = plan_cost(v.sql)
            except Exception as e:  # noqa: BLE001
                cost, problem = None, f"PostgreSQL rejected the query: {str(e).splitlines()[0]}"
                att.update(outcome="db_error", error=str(e).splitlines()[0])
            if cost is not None and cost > settings.sql_max_cost:
                problem = (f"The query plan is too expensive (estimated cost {cost:,.0f} > {settings.sql_max_cost:,.0f}); "
                           "check for a missing join condition.")
                att.update(outcome="cost_rejected", error=problem, plan_cost=cost)
            elif cost is not None:
                try:
                    out = run_readonly(v.sql)
                except Exception as e:  # noqa: BLE001
                    out, problem = None, f"PostgreSQL error: {str(e).splitlines()[0]}"
                    att.update(outcome="db_error", error=str(e).splitlines()[0])
                if out is not None:
                    cand = {"plan": plan, "sql": v.sql, "tables": v.tables, "cost": cost, **out}
                    missing = missing_record_keys(v.sql, out["columns"])
                    att.update(rows=out["row_count"], plan_cost=cost)
                    if out["row_count"] == 0 and not checked_empty:
                        checked_empty = True
                        best = best or cand
                        att.update(outcome="empty_result")
                        problem = ("The query returned 0 rows. Check every filter value against RESOLVED VALUES and the "
                                   "listed column values. If an empty result is genuinely correct, return the SAME sql.")
                    elif missing and not checked_keys:
                        checked_keys = True
                        best = cand
                        att.update(outcome="missing_record_keys", error=f"missing {', '.join(missing)}")
                        problem = (f"The result lists records but omits their key column(s) {', '.join(missing)}. "
                                   "Return the same query with those key columns (and names) added to the SELECT list.")
                    else:
                        best = cand
                        att.update(outcome="ok")
        att["ms"] = round((time.perf_counter() - t0) * 1000, 1)
        res.attempts.append(att)
        trace.append({"step": "sql_attempt", **{k: v for k, v in att.items()}})
        if att.get("outcome") == "ok":
            break
        feedback = f"\n\nYOUR PREVIOUS SQL:\n{sql}\n\nPROBLEM: {problem}\nReturn a corrected JSON object."

    if best is not None:
        p = best["plan"]
        res.ok = True
        res.sql, res.tables, res.plan_cost = best["sql"], best["tables"], best["cost"]
        res.columns, res.rows, res.row_count, res.ms = best["columns"], best["rows"], best["row_count"], best["ms"]
        res.intent = p.get("intent", "")
        res.assumptions = [str(a) for a in (p.get("assumptions") or [])][:6]
        if linked.ambiguous:
            res.assumptions.append("Ambiguous name: " + "; ".join(linked.ambiguous))
    elif not res.reason:
        res.reason = res.attempts[-1].get("error", "no valid SQL produced") if res.attempts else "no attempt made"
    return res
