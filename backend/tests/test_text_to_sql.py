"""Dynamic Text-to-SQL engine: deterministic tests with a scripted LLM (no network).
The scripted model returns predetermined JSON plans, so every branch of the loop (validation repair,
DB-error repair, cost guard, empty-result confirmation, provenance repair, bounded attempts, cannot-answer,
LLM failure -> template fallback) is exercised against the real database and the real safety layers."""
from __future__ import annotations

import json

import pytest

from app.llm.provider import LLM
from app.routing.entities import extract
from app.structured.schema_context import describe, get_schema, join_paths
from app.structured.service import retrieve_structured
from app.structured.text_to_sql import missing_record_keys, parse_response, text_to_sql
from app.structured.validator import outer_student_filter, validate_sql
from app.structured.value_linking import link_values


class ScriptedLLM(LLM):
    name = "scripted"
    available = True

    def __init__(self, *responses):
        self.responses = list(responses)
        self.prompts: list[str] = []

    def complete(self, system: str, user: str) -> str:
        self.prompts.append(user)
        if not self.responses:
            raise RuntimeError("script exhausted")
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r if isinstance(r, str) else json.dumps(r)


def plan(sql, **kw):
    return {"intent": kw.get("intent", "test"), "tables": [], "assumptions": kw.get("assumptions", []), "sql": sql}


def run(q, *responses):
    llm = ScriptedLLM(*responses)
    trace: list = []
    return text_to_sql(q, extract(q), llm, trace), llm, trace


# ---------------- generation loop ----------------
def test_join_aggregate_first_attempt():
    sql = ("SELECT d.dept_id, d.name, ROUND(AVG(s.cgpa), 2) AS avg_cgpa FROM students s "
           "JOIN departments d ON d.dept_id = s.dept_id GROUP BY d.dept_id, d.name ORDER BY avg_cgpa DESC")
    r, _, _ = run("Average CGPA per department?", plan(sql, assumptions=["all students"]))
    assert r.ok and r.row_count == 5 and len(r.attempts) == 1 and r.attempts[0]["outcome"] == "ok"
    assert set(r.tables) == {"students", "departments"} and r.assumptions == ["all students"]
    assert r.plan_cost and r.plan_cost < 1_000_000


def test_unknown_column_is_repaired_with_precise_feedback():
    bad = "SELECT s.student_id, s.full_name FROM students s WHERE s.status = 'probation'"
    good = "SELECT s.student_id, s.first_name, s.last_name FROM students s WHERE s.status = 'probation'"
    r, llm, _ = run("Students on probation?", plan(bad), plan(good))
    assert r.ok and r.row_count == 10
    assert r.attempts[0]["outcome"] == "validation_error" and "full_name" in r.attempts[0]["error"]
    assert "PROBLEM" in llm.prompts[1] and "full_name" in llm.prompts[1]


def test_database_error_is_fed_back():
    bad = "SELECT student_id, cgpa FROM students WHERE cgpa > 'high'"
    good = "SELECT student_id, cgpa FROM students WHERE cgpa > 3.9"
    r, llm, _ = run("Students with very high CGPA", plan(bad), plan(good))
    assert r.ok and r.attempts[0]["outcome"] == "db_error"
    assert "PostgreSQL" in llm.prompts[1]


def test_cost_guard_rejects_cartesian_product():
    cart = "SELECT s.student_id FROM students s, enrolments e, fee_ledger f"
    r, _, _ = run("Everything", plan(cart), plan(cart), plan(cart))
    assert not r.ok and all(a["outcome"] == "cost_rejected" for a in r.attempts)


def test_attempts_are_bounded_and_nothing_unsafe_executes():
    r, llm, _ = run("Remove students", plan("DELETE FROM students"), plan("DROP TABLE students"),
                    plan("SELECT 1; DELETE FROM students"), plan("SELECT 1"))
    assert not r.ok and len(r.attempts) == 3            # 1 + SQL_MAX_REPAIRS (2)
    assert all(a["outcome"] == "validation_error" for a in r.attempts)
    assert len(llm.responses) == 1                       # the 4th response was never requested


def test_empty_result_confirmed_by_model():
    sql = "SELECT f.faculty_id, f.full_name FROM faculty f WHERE NOT EXISTS (SELECT 1 FROM courses c WHERE c.faculty_id = f.faculty_id)"
    r, llm, _ = run("Which faculty teach no course?", plan(sql), plan(sql))
    assert r.ok and r.row_count == 0
    assert [a["outcome"] for a in r.attempts] == ["empty_result", "confirmed"]
    assert "0 rows" in llm.prompts[1]


def test_empty_result_repaired_with_correct_value():
    bad = "SELECT student_id FROM students WHERE dept_id = 'Computer Science'"
    good = "SELECT student_id FROM students WHERE dept_id = 'CSE'"
    r, _, _ = run("Students in Computer Science", plan(bad), plan(good))
    assert r.ok and r.row_count > 0 and r.attempts[0]["outcome"] == "empty_result"


def test_provenance_repair_adds_record_key():
    bad = "SELECT first_name, last_name FROM students WHERE status = 'probation'"
    good = "SELECT student_id, first_name, last_name FROM students WHERE status = 'probation'"
    r, llm, _ = run("Who is on probation?", plan(bad), plan(good))
    assert r.ok and "student_id" in r.columns
    assert r.attempts[0]["outcome"] == "missing_record_keys" and "student_id" in llm.prompts[1]


def test_cannot_answer_is_respected_without_template_guess():
    llm = ScriptedLLM({"sql": None, "reason": "No salary data in the schema"})
    trace: list = []
    ev = retrieve_structured("What is the salary of Prof. Priya Raman?", extract("salary of Prof. Priya Raman"), llm, trace)
    assert ev == [] and any(t.get("outcome") == "cannot_answer" for t in trace)


def test_llm_failure_falls_back_to_templates():
    q = "What is the outstanding fee balance for student HU2023-0142?"
    ev = retrieve_structured(q, extract(q), ScriptedLLM(TimeoutError("provider down")), [])
    assert ev and ev[0].source == "template_fallback" and ev[0].intent == "student_fee_balance"
    row = dict(zip(ev[0].columns, ev[0].rows[0]))
    assert row["outstanding_balance"] == 1325.0


def test_llm_evidence_carries_provenance_fields():
    q = "Which students have a higher CGPA than HU2023-0142?"
    sql = ("SELECT student_id, first_name, last_name, cgpa FROM students "
           "WHERE cgpa > (SELECT cgpa FROM students WHERE student_id = 'HU2023-0142') ORDER BY cgpa DESC")
    ev = retrieve_structured(q, extract(q), ScriptedLLM(plan(sql, assumptions=["all students"])), [])
    e = ev[0]
    assert e.source == "llm" and e.row_count == 16          # comparison rows are NOT trimmed by the record guard
    assert "HU2023-0142" not in {r[0] for r in e.rows}
    assert e.attempts and e.plan_cost and "students" in e.tables and "Assumptions: all students" in e.text


def test_record_guard_trims_other_students_in_single_record_query():
    q = "What is the CGPA of HU2023-0142?"
    sql = "SELECT student_id, cgpa FROM students WHERE student_id = 'HU2023-0142' OR student_id = 'HU2024-0057'"
    ev = retrieve_structured(q, extract(q), ScriptedLLM(plan(sql)), [])
    assert [r[0] for r in ev[0].rows] == ["HU2023-0142"]


def test_prompt_contains_schema_glossary_and_resolved_values():
    q = "How many credits is Aarav Sharma taking this term?"
    _, llm, _ = run(q, plan("SELECT student_id, current_credits FROM v_student_current_load WHERE student_id = 'HU2023-0142'"))
    p = llm.prompts[0]
    assert "students.student_id = 'HU2023-0142'" in p           # value linking
    assert "v_student_current_load" in p and "GLOSSARY" in p
    assert "enrolments.student_id = students.student_id" in p or "students" in p


def test_hybrid_context_only_for_hybrid():
    q = "Is student HU2023-0142 eligible for the Merit Excellence Scholarship?"
    llm = ScriptedLLM(plan("SELECT student_id, cgpa FROM students WHERE student_id = 'HU2023-0142'"))
    text_to_sql(q, extract(q), llm, [], hybrid=True)
    assert "policy documents" in llm.prompts[0]
    llm2 = ScriptedLLM(plan("SELECT student_id, cgpa FROM students WHERE student_id = 'HU2023-0142'"))
    text_to_sql(q, extract(q), llm2, [])
    assert "CONTEXT: this question" not in llm2.prompts[0]


def test_hybrid_always_has_complete_record_even_if_llm_sql_is_partial():
    """Regression (2026-11-24): the LLM's SQL fetched only CGPA, so the answer said overdue status was 'not verifiable'."""
    q = "Is student HU2023-0142 eligible for the Merit Excellence Scholarship?"
    partial = plan("SELECT student_id, cgpa, study_mode, year_of_study FROM students WHERE student_id = 'HU2023-0142'")
    ev = retrieve_structured(q, extract(q), ScriptedLLM(partial), [], hybrid=True)
    assert [e.id for e in ev] == ["S1", "S2"] and ev[0].source == "record" and ev[1].source == "llm"
    rec = dict(zip(ev[0].columns, ev[0].rows[0]))
    assert rec["overdue_balance"] == 1325.0 and rec["days_overdue"] > 0 and rec["cgpa"] == 3.62
    assert "household_income" not in rec                    # merit question: income not exposed
    # LLM failure on a hybrid question: the record sheet alone still answers the record half
    ev2 = retrieve_structured(q, extract(q), ScriptedLLM(TimeoutError()), [], hybrid=True)
    assert [e.source for e in ev2] == ["record"]


# ---------------- helpers ----------------
@pytest.mark.parametrize("text,expected", [
    ('{"intent": "x", "sql": "SELECT 1"}', "SELECT 1"),
    ('```json\n{"sql": "SELECT 2", "assumptions": []}\n```', "SELECT 2"),
    ("```sql\nSELECT 3\n```", "SELECT 3"),
    ('Here you go: {"sql": null, "reason": "no data"}', None),
])
def test_parse_response(text, expected):
    assert parse_response(text)["sql"] == expected


def test_join_only_table_does_not_force_its_key():
    """Regression: courses used only to connect faculty and enrolments forced course_code into the result
    (faculty x course rows), and the answer then counted 22 rows as 22 faculty instead of 14."""
    sql = ("SELECT DISTINCT f.faculty_id, f.full_name FROM uni.enrolments e JOIN uni.courses c ON c.course_code = e.course_code "
           "JOIN uni.faculty f ON f.faculty_id = c.faculty_id")
    assert missing_record_keys(sql, ["faculty_id", "full_name"]) == []
    assert missing_record_keys("SELECT f.full_name FROM faculty f JOIN courses c ON c.faculty_id = f.faculty_id",
                               ["full_name"]) == ["faculty_id"]


def test_distinct_counts_reported_when_rows_repeat_entities():
    from app.structured.service import _distinct_counts
    assert _distinct_counts(["faculty_id", "course_code"], [["F1", "C1"], ["F1", "C2"], ["F2", "C3"]]) == {"faculty_id": 2}
    assert _distinct_counts(["student_id"], [["S1"], ["S2"]]) == {}


def test_missing_record_keys():
    assert missing_record_keys("SELECT first_name FROM students", ["first_name"]) == ["student_id"]
    assert missing_record_keys("SELECT dept_id, COUNT(*) FROM students GROUP BY dept_id", ["dept_id", "count"]) == []
    assert missing_record_keys("SELECT AVG(cgpa) FROM students", ["avg"]) == []
    assert missing_record_keys("SELECT student_id FROM students", ["student_id"]) == []


def test_outer_student_filter():
    assert outer_student_filter("SELECT * FROM students WHERE student_id = 'HU2023-0142'")
    assert outer_student_filter("SELECT * FROM students WHERE student_id IN ('HU2023-0142', 'HU2024-0057')")
    assert not outer_student_filter("SELECT * FROM students WHERE cgpa > (SELECT cgpa FROM students WHERE student_id = 'HU2023-0142')")


# ---------------- validator v2 ----------------
SCHEMA = None


def _schema():
    global SCHEMA
    SCHEMA = SCHEMA or get_schema().sqlglot_schema()
    return SCHEMA


@pytest.mark.parametrize("sql", [
    "WITH t AS (DELETE FROM students RETURNING *) SELECT * FROM t",   # data-modifying CTE
    "SELECT * FROM students; DROP TABLE students",
    "SELECT * FROM rag.chunks",
    "SELECT pg_sleep(10)",
    "SELECT * FROM students FOR UPDATE",
    "SELECT studnt_id FROM students",
])
def test_validator_v2_rejects(sql):
    assert not validate_sql(sql, schema=_schema()).ok


@pytest.mark.parametrize("sql", [
    "SELECT s.student_id, v.overdue_balance FROM students s JOIN v_student_fee_status v USING (student_id)",
    "SELECT dept_id, RANK() OVER (ORDER BY AVG(cgpa) DESC) FROM students GROUP BY dept_id",
    "WITH x AS (SELECT dept_id, AVG(cgpa) a FROM students GROUP BY dept_id) SELECT * FROM x WHERE a > 3",
    "SELECT student_id FROM students WHERE cgpa > (SELECT AVG(cgpa) FROM students)",
])
def test_validator_v2_accepts_analytics(sql):
    v = validate_sql(sql, schema=_schema())
    assert v.ok, v.error
    assert "LIMIT" in v.sql.upper()


# ---------------- schema context & value linking ----------------
def test_schema_context_from_catalogue():
    s = get_schema()
    assert ("enrolments", "student_id", "students", "student_id") in s.fks
    assert s.samples["students.status"] == ["active", "on_leave", "probation"]
    assert {"v_student_fee_status", "v_student_current_load"} <= set(s.tables)
    assert any("enrolments" in p for p in join_paths(["students", "courses"]))
    assert "values: 'active', 'on_leave', 'probation'" in describe(["students"])


@pytest.mark.parametrize("q,table,value", [
    ("How many credits is Aarav Sharma taking?", "students", "HU2023-0142"),
    ("Average CGPA in Computer Science", "departments", "CSE"),
    ("Which courses does Dr. Aisha Bello teach?", "faculty", "F-CSE-03"),
    ("Average attendance in Database Systems", "courses", "CS301"),
    ("Students in the MSc Data Science programme", "programmes", "MSC-DS"),
    ("Who holds the Merit Excellence Scholarship?", "scholarships", "SCH-MERIT"),
])
def test_value_linking(q, table, value):
    links = link_values(q, extract(q)).links
    assert any(lk.table == table and lk.value == value for lk in links), [lk.hint() for lk in links]


def test_ambiguous_name_is_reported_not_guessed():
    lv = link_values("What is Jessica White's CGPA?", extract("What is Jessica White's CGPA?"))
    assert not any(lk.table == "students" for lk in lv.links)
    assert lv.ambiguous and "HU2026-2580" in lv.ambiguous[0] and "HU2026-5348" in lv.ambiguous[0]
