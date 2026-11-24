"""AST-level SQL guard (sqlglot). First of four safety layers:
validator -> SET LOCAL ROLE app_reader (SELECT-only grants) -> READ ONLY txn -> statement_timeout."""
from __future__ import annotations

from dataclasses import dataclass, field

import sqlglot
from sqlglot import exp

from ..config import settings

ALLOWED_TABLES = {"students", "enrolments", "fee_ledger", "courses", "faculty", "departments",
                  "programmes", "timetable", "scholarships", "scholarship_awards",
                  "v_student_fee_status", "v_student_current_load"}   # governed views (db/views.sql)
SAFE_ANON_FUNCS = {"to_char", "date_part", "string_agg", "initcap", "format", "age", "justify_interval"}
DENY_FUNCS = {"dblink", "set_config", "current_setting", "query_to_xml", "lo_import", "lo_export", "copy"}
_FORBIDDEN = tuple(t for t in (getattr(exp, n, None) for n in (
    "Insert", "Update", "Delete", "Drop", "Create", "Alter", "AlterTable", "Merge", "TruncateTable",
    "Command", "Into", "Grant", "Revoke", "Transaction", "Commit", "Rollback", "Set", "Use", "Copy", "Lock",
)) if isinstance(t, type))


@dataclass
class Validation:
    ok: bool
    sql: str = ""
    error: str = ""
    tables: list[str] = field(default_factory=list)


def validate_sql(sql: str, max_rows: int | None = None, schema: dict | None = None) -> Validation:
    """schema (optional, {'uni': {table: {column: type}}}) enables the column-existence check, so a
    hallucinated column is rejected with a precise message before the database is touched."""
    max_rows = max_rows or settings.sql_max_rows
    sql = (sql or "").strip().rstrip(";").strip()
    if not sql:
        return Validation(False, error="Empty SQL")
    try:
        stmts = [s for s in sqlglot.parse(sql, read="postgres") if s is not None]
    except sqlglot.errors.ParseError as e:
        return Validation(False, error=f"Parse error: {str(e).splitlines()[0]}")
    if len(stmts) != 1:
        return Validation(False, error="Exactly one statement is allowed")
    tree = stmts[0]
    if not isinstance(tree, exp.Query):
        return Validation(False, error=f"Only SELECT queries are allowed (got {tree.key.upper()})")
    for node in tree.walk():
        if _FORBIDDEN and isinstance(node, _FORBIDDEN):
            return Validation(False, error=f"Forbidden operation: {node.key.upper()}")
    if tree.find(exp.Lock) if hasattr(exp, "Lock") else False:
        return Validation(False, error="Row locking clauses are not allowed")

    ctes = {c.alias_or_name.lower() for c in tree.find_all(exp.CTE)}
    tables = []
    for t in tree.find_all(exp.Table):
        name, prefix = t.name.lower(), (t.db or "").lower()
        if not name:
            return Validation(False, error="Table functions are not allowed")
        if name in ctes and not prefix:
            continue
        if prefix not in ("", "uni") or name not in ALLOWED_TABLES:
            return Validation(False, error=f"Table not allowed: {prefix + '.' if prefix else ''}{name}")
        tables.append(name)

    for f in tree.find_all(exp.Func):
        fname = (f.name if isinstance(f, exp.Anonymous) else f.sql_name()).lower()
        if fname.startswith("pg_") or fname in DENY_FUNCS:
            return Validation(False, error=f"Function not allowed: {fname}")
        if isinstance(f, exp.Anonymous) and fname not in SAFE_ANON_FUNCS:
            return Validation(False, error=f"Unknown function not allowed: {fname}")

    if schema:
        err = _check_columns(tree, schema)
        if err:
            return Validation(False, error=err)

    # enforce a row limit on the outermost query
    limit = tree.args.get("limit")
    lit = limit.expression if limit is not None else None
    if limit is None or not isinstance(lit, exp.Literal) or int(lit.this) > max_rows:
        tree = tree.limit(max_rows) if limit is None else tree.limit(min(max_rows, _int(lit, max_rows)))
    return Validation(True, sql=tree.sql(dialect="postgres"), tables=sorted(set(tables)))


def _check_columns(tree: exp.Expression, schema: dict) -> str:
    """Resolve every column against the real schema (sqlglot qualify). Only unresolvable/unknown
    columns are reported; any other optimiser limitation is not treated as an error (the DB still checks)."""
    from sqlglot.optimizer.qualify import qualify
    try:
        qualify(tree.copy(), schema=schema, db="uni", dialect="postgres", validate_qualify_columns=True,
                identify=False)
    except Exception as e:  # noqa: BLE001 - sqlglot raises OptimizeError for unknown columns
        msg = str(e).splitlines()[0]
        if "column" in msg.lower():
            return f"Unknown column: {msg}"
    return ""


def outer_student_filter(sql: str) -> bool:
    """True when the OUTER query filters on specific student_id values (a single-record question).
    Comparison queries that only use a student inside a subquery ('higher CGPA than HU2023-0142')
    are not single-record queries, so the record guard must not trim them."""
    try:
        tree = sqlglot.parse_one(sql, read="postgres")
    except Exception:  # noqa: BLE001
        return False
    where = tree.args.get("where") if isinstance(tree, exp.Select) else None
    if where is None:
        return False
    for node in where.find_all(exp.EQ, exp.In):
        if node.find_ancestor(exp.Subquery):
            continue
        cols = [c for c in node.find_all(exp.Column) if not c.find_ancestor(exp.Subquery)]
        if any(c.name.lower() == "student_id" for c in cols) and not node.find(exp.Subquery, exp.Select):
            return True
    return False


def _int(lit, default: int) -> int:
    try:
        return int(lit.this)
    except Exception:
        return default
