"""Deterministic, parameterised SQL templates for high-frequency intents.
They guarantee exact numbers without an LLM and are validated by the same sqlglot guard in tests."""
from __future__ import annotations

import re
from dataclasses import dataclass

from ..routing.entities import Entities

T = "'Fall-2026'"


@dataclass(frozen=True)
class Template:
    id: str
    description: str
    needs: str            # student | course | none
    triggers: str         # regex over lower-cased question
    sql: str


TEMPLATES: list[Template] = [
    Template("student_fee_balance", "Fee account summary and outstanding balance for a student", "student",
             r"fee|balance|owe|outstanding|dues?\b|paid|pay|payment|overdue|tuition|eligib|scholarship|invoice",
             f"""SELECT s.student_id, s.first_name || ' ' || s.last_name AS student_name,
  SUM(l.amount) FILTER (WHERE l.txn_type = 'tuition_charge' AND l.term = {T}) AS current_term_tuition,
  SUM(l.amount) FILTER (WHERE l.term = {T}) AS current_term_balance,
  CASE WHEN SUM(l.amount) > 0 AND CURRENT_DATE > MAX(l.due_date) FILTER (WHERE l.term = {T})
       THEN SUM(l.amount) ELSE 0 END AS overdue_balance,
  CASE WHEN SUM(l.amount) > 0 AND CURRENT_DATE > MAX(l.due_date) FILTER (WHERE l.term = {T})
       THEN CURRENT_DATE - MAX(l.due_date) FILTER (WHERE l.term = {T}) ELSE 0 END AS days_overdue,
  CURRENT_DATE AS as_of_date,
  SUM(l.amount) FILTER (WHERE l.txn_type = 'tuition_charge') AS total_tuition_charged_all_terms,
  COALESCE(SUM(l.amount) FILTER (WHERE l.txn_type = 'late_fee'), 0) AS late_fees,
  COALESCE(-SUM(l.amount) FILTER (WHERE l.txn_type = 'scholarship_credit'), 0) AS scholarship_credits,
  COALESCE(-SUM(l.amount) FILTER (WHERE l.txn_type = 'payment'), 0) AS total_paid,
  SUM(l.amount) AS outstanding_balance,
  MAX(l.due_date) FILTER (WHERE l.term = {T}) AS current_term_due_date
FROM uni.students s JOIN uni.fee_ledger l ON l.student_id = s.student_id
WHERE s.student_id = %(sid)s GROUP BY s.student_id, s.first_name, s.last_name"""),
    Template("student_profile", "Academic profile: programme, year, status, CGPA, active scholarships", "student",
             r"cgpa|gpa|profile|standing|programme|program|year of study|status|eligib|scholarship|probation|who is|details|about|mode|full.?time|qualif|income",
             f"""SELECT s.student_id, s.first_name || ' ' || s.last_name AS student_name, p.name AS programme,
  d.name AS department, s.year_of_study, s.status, s.study_mode, s.cgpa, s.household_income,
  (SELECT string_agg(sc.name || ' (' || a.status || ')', ', ') FROM uni.scholarship_awards a
     JOIN uni.scholarships sc ON sc.scholarship_id = a.scholarship_id WHERE a.student_id = s.student_id) AS scholarships_held
FROM uni.students s JOIN uni.programmes p ON p.programme_id = s.programme_id
JOIN uni.departments d ON d.dept_id = s.dept_id WHERE s.student_id = %(sid)s"""),
    Template("student_current_courses", "Courses a student is taking this term with instructors and attendance", "student",
             r"\bcourses?\b|enrolled in|taking|registered|\bclass(es)?\b|subjects?|modules?|attendance|instructors?|teach|credits",
             f"""SELECT e.course_code, c.title, c.credits, f.full_name AS instructor, e.status, e.attendance_pct
FROM uni.enrolments e JOIN uni.courses c ON c.course_code = e.course_code
JOIN uni.faculty f ON f.faculty_id = c.faculty_id
WHERE e.student_id = %(sid)s AND e.term = {T} ORDER BY e.course_code"""),
    Template("student_timetable", "A student's weekly timetable for the current term", "student",
             r"timetable|schedule|when|class times|room|lecture|lab|monday|tuesday|wednesday|thursday|friday",
             f"""SELECT t.day_of_week, t.start_time, t.end_time, t.course_code, c.title, t.session_type, t.room
FROM uni.enrolments e JOIN uni.timetable t ON t.course_code = e.course_code AND t.term = e.term
JOIN uni.courses c ON c.course_code = t.course_code
WHERE e.student_id = %(sid)s AND e.term = {T} AND e.status = 'enrolled'
ORDER BY array_position(ARRAY['Monday','Tuesday','Wednesday','Thursday','Friday'], t.day_of_week), t.start_time"""),
    Template("student_grades", "Completed courses with grades", "student",
             r"grade|transcript|result|marks|scored|passed|failed|performance",
             """SELECT e.term, e.course_code, c.title, c.credits, e.grade_letter, e.grade_points
FROM uni.enrolments e JOIN uni.courses c ON c.course_code = e.course_code
WHERE e.student_id = %(sid)s AND e.status = 'completed' ORDER BY e.term, e.course_code"""),
    Template("course_overview", "Course instructor, capacity and current enrolment", "course",
             r"who teaches|instructor|lecturer|enrol|capacity|seats|how many students|full|size|credits|about|details",
             f"""SELECT c.course_code, c.title, d.name AS department, f.full_name AS instructor, c.credits, c.capacity,
  (SELECT count(*) FROM uni.enrolments e WHERE e.course_code = c.course_code AND e.term = {T}
     AND e.status = 'enrolled') AS enrolled_fall_2026
FROM uni.courses c JOIN uni.faculty f ON f.faculty_id = c.faculty_id
JOIN uni.departments d ON d.dept_id = c.dept_id WHERE c.course_code = %(course)s"""),
    Template("course_timetable", "When and where a course meets", "course",
             r"when|schedule|timetable|room|time|meet|lecture|lab|where",
             f"""SELECT t.course_code, c.title, t.day_of_week, t.start_time, t.end_time, t.session_type, t.room
FROM uni.timetable t JOIN uni.courses c ON c.course_code = t.course_code
WHERE t.course_code = %(course)s AND t.term = {T} ORDER BY t.slot_id"""),
    Template("course_enrolment_ranking", "Courses ranked by current enrolment and fill rate", "none",
             r"(most|highest|largest|popular|fewest|least|lowest|rank|top).*(enrol|students|course|class)|(course|class).*(most|highest|popular|fullest)",
             f"""SELECT c.course_code, c.title, c.capacity, count(e.enrolment_id) AS enrolled_fall_2026,
  round(100.0 * count(e.enrolment_id) / c.capacity, 1) AS fill_rate_pct
FROM uni.courses c LEFT JOIN uni.enrolments e ON e.course_code = c.course_code AND e.term = {T} AND e.status = 'enrolled'
GROUP BY c.course_code, c.title, c.capacity ORDER BY enrolled_fall_2026 DESC LIMIT 10"""),
    Template("dept_student_stats", "Student counts and average CGPA per department", "none",
             r"(how many|number of|count|average|mean|avg).*(students|cgpa|gpa)|(students|cgpa|gpa).*(per|by|each|across) (department|dept)",
             """SELECT d.name AS department, count(*) AS students,
  count(*) FILTER (WHERE s.status = 'active') AS active, count(*) FILTER (WHERE s.status = 'probation') AS on_probation,
  round(avg(s.cgpa), 2) AS average_cgpa
FROM uni.students s JOIN uni.departments d ON d.dept_id = s.dept_id GROUP BY d.name ORDER BY students DESC"""),
    Template("outstanding_by_dept", "Students with outstanding fee balances, by department", "none",
             r"(outstanding|overdue|unpaid|owe|arrears|debt|balance)",
             """WITH bal AS (SELECT student_id, SUM(amount) AS balance FROM uni.fee_ledger GROUP BY student_id)
SELECT d.name AS department, count(*) FILTER (WHERE b.balance > 0) AS students_with_balance,
  round(COALESCE(SUM(b.balance) FILTER (WHERE b.balance > 0), 0), 2) AS total_outstanding
FROM bal b JOIN uni.students s ON s.student_id = b.student_id JOIN uni.departments d ON d.dept_id = s.dept_id
GROUP BY d.name ORDER BY total_outstanding DESC"""),
    Template("low_attendance", "Students below the 75% attendance threshold this term", "none",
             r"attendance|below 75|absent|barred",
             f"""SELECT e.student_id, s.first_name || ' ' || s.last_name AS student_name, e.course_code, e.attendance_pct
FROM uni.enrolments e JOIN uni.students s ON s.student_id = e.student_id
WHERE e.term = {T} AND e.status = 'enrolled' AND e.attendance_pct < 75 ORDER BY e.attendance_pct"""),
    Template("scholarship_recipients", "Number of recipients and total value per scholarship", "none",
             r"scholarship|award|grant|assistantship|recipient",
             """SELECT sc.name AS scholarship, count(a.award_id) AS recipients, COALESCE(SUM(a.amount), 0) AS total_annual_value
FROM uni.scholarships sc LEFT JOIN uni.scholarship_awards a ON a.scholarship_id = sc.scholarship_id AND a.status = 'active'
GROUP BY sc.name ORDER BY recipients DESC"""),
]
BY_ID = {t.id: t for t in TEMPLATES}

AGG_HINT = re.compile(r"how many|number of|count|total|average|avg|mean|which students|list (all|the) students|per department|by department|across|most|highest|largest|popular|fewest|least|lowest|top \d*")


def match_templates(question: str, ents: Entities, max_n: int = 2, include_aggregates: bool = True,
                    default_entity: bool = True) -> list[tuple[Template, dict]]:
    """default_entity: when no intent keyword matches an entity question, fall back to the entity's
    default template (profile / course overview). Disabled when an LLM can write a more specific query."""
    q = question.lower()
    out: list[tuple[Template, dict]] = []
    if ents.student_ids:
        sid = ents.student_ids[0]
        out = [(t, {"sid": sid}) for t in TEMPLATES if t.needs == "student" and re.search(t.triggers, q)]
        if not out and default_entity:
            out = [(BY_ID["student_profile"], {"sid": sid})]
    elif ents.course_codes:
        c = ents.course_codes[0]
        out = [(t, {"course": c}) for t in TEMPLATES if t.needs == "course" and re.search(t.triggers, q)]
        if not out and default_entity:
            out = [(BY_ID["course_overview"], {"course": c})]
    elif include_aggregates and AGG_HINT.search(q):
        # most specific intent first; generic department statistics last
        order = ["outstanding_by_dept", "low_attendance", "scholarship_recipients", "course_enrolment_ranking",
                 "dept_student_stats"]
        out = [(BY_ID[i], {}) for i in order if re.search(BY_ID[i].triggers, q)][:1]
    return out[:max_n]
