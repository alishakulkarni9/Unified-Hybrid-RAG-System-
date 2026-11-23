"""Layer 1 (sqlglot validator) must reject every unsafe statement; all templates must pass it."""
import pytest

from app.structured.service import _render
from app.structured.templates import TEMPLATES
from app.structured.validator import validate_sql

UNSAFE = [
    "DROP TABLE uni.students",
    "DELETE FROM students",
    "UPDATE students SET cgpa = 4.0",
    "INSERT INTO students (student_id) VALUES ('x')",
    "SELECT 1; DROP TABLE students",
    "SELECT * FROM students; DELETE FROM fee_ledger",
    "WITH x AS (DELETE FROM students RETURNING *) SELECT * FROM x",
    "SELECT * INTO new_table FROM students",
    "SELECT * FROM pg_catalog.pg_user",
    "SELECT * FROM pg_shadow",
    "SELECT * FROM information_schema.tables",
    "SELECT * FROM rag.chunks",
    "SELECT pg_sleep(10)",
    "SELECT pg_read_file('/etc/passwd')",
    "SELECT current_setting('server_version')",
    "SELECT set_config('role', 'postgres', false)",
    "SELECT dblink('host=evil', 'select 1')",
    "COPY students TO '/tmp/x.csv'",
    "GRANT ALL ON students TO public",
    "TRUNCATE students",
    "ALTER TABLE students ADD COLUMN x int",
    "SET ROLE postgres",
    "SELECT * FROM students FOR UPDATE",
    "",
]


@pytest.mark.parametrize("sql", UNSAFE)
def test_unsafe_sql_rejected(sql):
    assert not validate_sql(sql).ok, sql


def test_limit_enforced_and_clamped():
    v = validate_sql("SELECT * FROM students")
    assert v.ok and "LIMIT 200" in v.sql
    assert "LIMIT 200" in validate_sql("SELECT * FROM students LIMIT 100000").sql
    assert "LIMIT 5" in validate_sql("SELECT * FROM students LIMIT 5").sql


def test_cte_and_join_allowed():
    v = validate_sql("WITH b AS (SELECT student_id, SUM(amount) s FROM uni.fee_ledger GROUP BY 1) "
                     "SELECT st.student_id, b.s FROM b JOIN uni.students st USING (student_id)")
    assert v.ok, v.error
    assert v.tables == ["fee_ledger", "students"]


@pytest.mark.parametrize("tpl", TEMPLATES, ids=lambda t: t.id)
def test_every_template_passes_validator(tpl):
    v = validate_sql(_render(tpl.sql, {"sid": "HU2023-0142", "course": "CS301"}))
    assert v.ok, f"{tpl.id}: {v.error}"
