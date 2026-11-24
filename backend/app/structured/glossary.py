"""Business glossary for Text-to-SQL: one definition per concept, so every generated query
computes the same thing the same way (the audit found 'average CGPA' computed once over active
students and once over all students). These are definitions, not question patterns."""
from __future__ import annotations

from ..config import settings

T = settings.current_term

GLOSSARY = [
    f"Current term = '{T}'. 'This term', 'currently', 'now' refer to it. Today's date is CURRENT_DATE.",
    "Student population: include ALL students in uni.students unless the question restricts it "
    "(e.g. 'active', 'on probation', 'full-time', a department or programme). Do not add a status filter on your own.",
    "Outstanding fee balance = SUM(fee_ledger.amount) over ALL terms (charges positive, payments/credits negative) "
    "= v_student_fee_status.outstanding_balance. Overdue balance / days overdue = v_student_fee_status columns.",
    f"'Enrolled in a course' = enrolments.status = 'enrolled' in term '{T}' (v_student_current_load.current_courses "
    "counts these). 'Took / completed' = status 'completed'. Grades: grade_letter / grade_points of completed rows.",
    "CGPA = students.cgpa (0-4 scale). Attendance = enrolments.attendance_pct.",
    "A student's department = students.dept_id; a course's department = courses.dept_id; "
    "a faculty member's department = faculty.dept_id. Course instructor = courses.faculty_id.",
    "Scholarship holders = scholarship_awards (status 'active' unless asked otherwise); scholarship rules "
    "(min_cgpa, annual_amount) = scholarships. Full eligibility criteria live in policy documents, not in SQL.",
    "Averages: ROUND(AVG(x), 2). Money: NUMERIC dollars.",
]


def glossary_text() -> str:
    return "\n".join(f"- {g}" for g in GLOSSARY)
