"""Schema knowledge for Text-to-SQL, read from the live database catalogue (never hand-maintained):
columns + types, primary keys, foreign keys, a join graph (networkx) for join-path hints,
and the real values of low-cardinality text columns (so filters use 'CSE', not 'Computer Science')."""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache

import networkx as nx

from ..db import query
from ..embeddings import embed_query
from ..ingestion.schema_mapping import TABLE_DESCRIPTIONS  # read-only reuse of the existing table descriptions

VIEW_DESCRIPTIONS = {
    "v_student_fee_status": "GOVERNED VIEW, one row per student: outstanding_balance (all terms), current_term_balance, "
                            "current_term_tuition, current_term_due_date, overdue_balance, days_overdue, total_paid, "
                            "scholarship_credits, late_fees, as_of_date. Use it for any fee balance / overdue question.",
    "v_student_current_load": "GOVERNED VIEW, one row per student: current_courses (count of Fall-2026 enrolled courses), "
                              "current_credits, avg_attendance_pct (current term). Use it for course-load / credits / "
                              "'enrolled in N courses' questions.",
}
# Views have no catalogue foreign keys; declare their logical key so join paths include them.
VIEW_KEYS = {"v_student_fee_status": ("student_id", "students", "student_id"),
             "v_student_current_load": ("student_id", "students", "student_id")}
SAMPLE_MAX_DISTINCT = 12
SAMPLE_SKIP = {"student_id", "first_name", "last_name", "email", "full_name", "description", "title", "name",
               "head_of_dept", "room", "research_area"}


@dataclass
class Table:
    name: str
    kind: str                                   # table | view
    columns: list[tuple[str, str]]
    pk: list[str] = field(default_factory=list)
    description: str = ""


@dataclass
class SchemaInfo:
    tables: dict[str, Table]
    fks: list[tuple[str, str, str, str]]        # (table, column, ref_table, ref_column)
    samples: dict[str, list[str]]               # "table.column" -> distinct values
    graph: nx.Graph

    def sqlglot_schema(self) -> dict:
        return {"uni": {t.name: dict(t.columns) for t in self.tables.values()}}


@lru_cache(maxsize=1)
def get_schema() -> SchemaInfo:
    cols = query("""SELECT c.table_name, c.column_name, c.data_type, t.table_type
                    FROM information_schema.columns c JOIN information_schema.tables t
                      ON t.table_schema = c.table_schema AND t.table_name = c.table_name
                    WHERE c.table_schema = 'uni' ORDER BY c.table_name, c.ordinal_position""")
    tables: dict[str, Table] = {}
    for t, c, dtype, ttype in cols:
        kind = "view" if ttype == "VIEW" else "table"
        tables.setdefault(t, Table(t, kind, [], description=TABLE_DESCRIPTIONS.get(t) or VIEW_DESCRIPTIONS.get(t, t)))
        tables[t].columns.append((c, dtype))
    for t, c in query("""SELECT tc.table_name, kcu.column_name FROM information_schema.table_constraints tc
                         JOIN information_schema.key_column_usage kcu USING (constraint_schema, constraint_name)
                         WHERE tc.table_schema = 'uni' AND tc.constraint_type = 'PRIMARY KEY'"""):
        if t in tables:
            tables[t].pk.append(c)
    fks = [tuple(r) for r in query("""
        SELECT cl.relname, a.attname, rcl.relname, ra.attname
        FROM pg_constraint k
        JOIN pg_class cl ON cl.oid = k.conrelid JOIN pg_namespace n ON n.oid = cl.relnamespace
        JOIN pg_class rcl ON rcl.oid = k.confrelid
        JOIN pg_attribute a ON a.attrelid = k.conrelid AND a.attnum = k.conkey[1]
        JOIN pg_attribute ra ON ra.attrelid = k.confrelid AND ra.attnum = k.confkey[1]
        WHERE k.contype = 'f' AND n.nspname = 'uni' ORDER BY 1, 2""")]
    fks += [(v, col, rt, rc) for v, (col, rt, rc) in VIEW_KEYS.items() if v in tables]
    for v, (col, _, _) in VIEW_KEYS.items():
        if v in tables:
            tables[v].pk = [col]

    g = nx.Graph()
    g.add_nodes_from(tables)
    for t, c, rt, rc in fks:
        g.add_edge(t, rt, on=f"{t}.{c} = {rt}.{rc}")

    samples: dict[str, list[str]] = {}
    for t in tables.values():
        text_cols = [c for c, d in t.columns if d in ("text", "character varying") and c not in SAMPLE_SKIP]
        if t.kind == "view" or not text_cols:
            continue
        aggs = ", ".join(f"(SELECT array_agg(DISTINCT {c} ORDER BY {c}) FROM uni.{t.name})" for c in text_cols)
        for c, vals in zip(text_cols, query(f"SELECT {aggs}")[0]):
            vals = [v for v in (vals or []) if v is not None]
            if 0 < len(vals) <= SAMPLE_MAX_DISTINCT:
                samples[f"{t.name}.{c}"] = vals
    return SchemaInfo(tables, fks, samples, g)


def join_paths(tables: list[str]) -> list[str]:
    """Join conditions connecting the given tables (approximate Steiner tree over the FK graph)."""
    s = get_schema()
    nodes = [t for t in dict.fromkeys(tables) if t in s.graph]
    if len(nodes) < 2:
        return []
    from networkx.algorithms.approximation import steiner_tree
    tree = steiner_tree(s.graph, nodes)
    return [s.graph.edges[u, v]["on"] for u, v in tree.edges]


def rank_tables(question: str, must: list[str] | None = None, k: int = 4) -> list[str]:
    """Schema linking: tables ranked by embedding similarity of their descriptions (rag.schema_docs),
    with tables implied by linked values first. Every table is still returned (the schema is small and
    dropping a table caused a wrong answer in the audit); the order and the join hints carry the signal."""
    s = get_schema()
    ranked = [r[0] for r in query("SELECT table_name FROM rag.schema_docs ORDER BY embedding <=> %s",
                                  [embed_query(question)])]
    order = list(dict.fromkeys((must or []) + ranked[:k]))
    if "students" in order:  # the governed views extend the students table
        order += [v for v in VIEW_KEYS if v in s.tables]
    order += [t for t in ranked if t not in order] + [t for t in s.tables if t not in order and t not in ranked]
    return [t for t in dict.fromkeys(order) if t in s.tables]


def describe(tables: list[str], full: int = 7) -> str:
    """Typed schema text for the prompt (tables in the given order). The first `full` tables get
    types, keys, references and real values; the rest are listed compactly (name + columns), so every
    table stays available while the prompt stays within the provider's tokens-per-minute budget."""
    s = get_schema()
    refs = {(t, c): f"{rt}.{rc}" for t, c, rt, rc in s.fks}
    out = []
    for i, name in enumerate(tables):
        t = s.tables[name]
        if i >= full:
            out.append(f"uni.{name} ({t.kind}): " + ", ".join(c for c, _ in t.columns))
            continue
        cols = []
        for c, d in t.columns:
            tag = " PK" if c in t.pk and t.kind == "table" else ""
            if (name, c) in refs:
                tag += f" -> {refs[(name, c)]}"
            vals = s.samples.get(f"{name}.{c}")
            if vals:
                tag += " values: " + ", ".join(f"'{v}'" for v in vals)
            cols.append(f"  {c} {d}{tag}")
        out.append(f"uni.{name} ({t.kind}) -- {t.description}\n" + "\n".join(cols))
    return "\n".join(out)
