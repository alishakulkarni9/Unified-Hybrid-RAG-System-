"""Schema mapping: turns relational rows into retrievable knowledge.
1) Entity cards (table-to-text) for courses, faculty, departments, programmes, scholarships —
   each tagged with source_table / primary key so a vector hit can be joined back to SQL.
2) Schema catalog: one natural-language description per table, embedded for schema linking."""
from __future__ import annotations

from ..db import admin_connect
from .chunker import Chunk

TABLE_DESCRIPTIONS = {
    "students": "Student master record: student_id (format HU2023-0142), name, programme, department, enrolment year, year_of_study, status (active/on_leave/probation/graduated), study_mode (full_time/part_time), cgpa (cumulative GPA 0-4), household_income.",
    "enrolments": "Course enrolments per student per term (e.g. 'Fall-2026' is the current term): status enrolled/completed/dropped, grade_letter, grade_points, attendance_pct. Use for courses taken, grades, attendance, class sizes.",
    "fee_ledger": "Fee transactions per student and term: tuition_charge and late_fee are positive, payment and scholarship_credit are negative. Outstanding balance = SUM(amount). due_date on tuition charges.",
    "courses": "Course catalogue: course_code (e.g. CS301), title, dept_id, credits, level UG/PG, faculty_id of the instructor, capacity, description.",
    "faculty": "Academic staff: faculty_id, full_name, dept_id, title, research_area, email.",
    "departments": "Departments: dept_id (CSE, EEE, BUS, MTH, EDU), name, head_of_dept, building.",
    "programmes": "Degree programmes: programme_id, name, dept_id, level UG/PG, duration_years, annual_tuition in USD.",
    "timetable": "Weekly class schedule for the current term: course_code, term, day_of_week, start_time, end_time, room, session_type lecture/lab.",
    "scholarships": "Scholarship catalogue: scholarship_id, name, award_type, annual_amount, min_cgpa, policy_section.",
    "scholarship_awards": "Scholarships awarded to students: student_id, scholarship_id, term, amount, status active/suspended/completed.",
}


def schema_catalog() -> list[tuple[str, str, str]]:
    """(table, description, compact DDL) read from information_schema."""
    with admin_connect() as conn:
        rows = conn.execute(
            "SELECT table_name, string_agg(column_name || ' ' || data_type, ', ' ORDER BY ordinal_position) "
            "FROM information_schema.columns WHERE table_schema='uni' GROUP BY table_name").fetchall()
    return [(t, TABLE_DESCRIPTIONS.get(t, t), f"uni.{t}({cols})") for t, cols in rows]


def entity_cards() -> list[tuple[dict, list[Chunk]]]:
    """Returns [(document_row, chunks)] for each entity type."""
    with admin_connect() as conn:
        q = lambda s: conn.execute(s).fetchall()  # noqa: E731
        courses = q("""
            SELECT c.course_code, c.title, d.name, c.credits, c.level, f.full_name, c.capacity, c.description,
                   (SELECT count(*) FROM uni.enrolments e WHERE e.course_code=c.course_code
                      AND e.term='Fall-2026' AND e.status='enrolled'),
                   (SELECT string_agg(t.day_of_week || ' ' || to_char(t.start_time,'HH24:MI') || '-' ||
                      to_char(t.end_time,'HH24:MI') || ' ' || t.session_type || ' in ' || t.room, '; ' ORDER BY t.slot_id)
                      FROM uni.timetable t WHERE t.course_code=c.course_code)
            FROM uni.courses c JOIN uni.departments d USING (dept_id) JOIN uni.faculty f USING (faculty_id)""")
        faculty = q("""
            SELECT f.faculty_id, f.full_name, f.title, d.name, f.research_area,
                   (SELECT string_agg(c.course_code || ' ' || c.title, ', ') FROM uni.courses c WHERE c.faculty_id=f.faculty_id)
            FROM uni.faculty f JOIN uni.departments d USING (dept_id)""")
        depts = q("""SELECT d.dept_id, d.name, d.head_of_dept, d.building,
                       (SELECT count(*) FROM uni.students s WHERE s.dept_id=d.dept_id AND s.status<>'graduated'),
                       (SELECT string_agg(p.name, ', ') FROM uni.programmes p WHERE p.dept_id=d.dept_id)
                     FROM uni.departments d""")
        progs = q("""SELECT p.programme_id, p.name, d.name, p.level, p.duration_years, p.annual_tuition
                     FROM uni.programmes p JOIN uni.departments d USING (dept_id)""")
        schol = q("SELECT scholarship_id, name, award_type, annual_amount, min_cgpa, policy_section FROM uni.scholarships")

    out = []

    def card(doc_id, table, pk, section, text, dept=None):
        return Chunk(f"{doc_id}#{pk}", doc_id, 1, section, "entity_card", text,
                     {"source_table": f"uni.{table}", "pk": pk, **({"dept": dept} if dept else {})})

    cs = [card("entity-courses", "courses", r[0], f"Course {r[0]}",
               f"Course {r[0]} '{r[1]}' is offered by {r[2]}. It is a {r[4]} course worth {r[3]} credits, "
               f"taught by {r[5]}. Capacity {r[6]}; {r[8]} students enrolled in Fall-2026. {r[7]} "
               f"Schedule: {r[9] or 'not scheduled this term'}.") for r in courses]
    fs = [card("entity-faculty", "faculty", r[0], r[1],
               f"{r[1]} is a {r[2]} in {r[3]}. Research area: {r[4]}. Teaches: {r[5] or 'no courses this year'}.")
          for r in faculty]
    ds = [card("entity-departments", "departments", r[0], r[1],
               f"{r[1]} ({r[0]}) is headed by {r[2]} and located in {r[3]}. It has {r[4]} current students "
               f"and offers: {r[5]}.") for r in depts]
    ps = [card("entity-programmes", "programmes", r[0], r[1],
               f"{r[1]} ({r[0]}) is a {r[3]} programme in {r[2]} lasting {r[4]} years. Annual tuition is ${r[5]:,.2f}.")
          for r in progs]
    ss = [card("entity-scholarships", "scholarships", r[0], r[1],
               f"{r[1]} ({r[0]}) is a {r[2]} award worth ${r[3]:,.2f} per year"
               + (f" with a minimum CGPA of {r[4]}" if r[4] is not None else "")
               + f". Full criteria: {r[5]}.") for r in schol]
    for doc_id, title, chunks in [("entity-courses", "Course catalogue (from database)", cs),
                                  ("entity-faculty", "Faculty directory (from database)", fs),
                                  ("entity-departments", "Departments (from database)", ds),
                                  ("entity-programmes", "Programmes and tuition (from database)", ps),
                                  ("entity-scholarships", "Scholarship catalogue (from database)", ss)]:
        out.append((dict(doc_id=doc_id, title=title, doc_type="entity_card", dept=None, year=2026,
                         source="postgres:uni"), chunks))
    return out
