"""Deterministic entity / filter extraction shared by router, SQL templates and graph."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from data_gen import university as U

STUDENT_RE = re.compile(r"\bHU\d{4}-\d{4}\b", re.I)
ALL_COURSES = list(U.COURSES) + list(U.PROJECT_COURSES)
COURSE_RE = re.compile(r"\b(" + "|".join(sorted({c[0][:2] for c in ALL_COURSES})) + r")\s?(\d{3})\b", re.I)
VALID_COURSES = {c[0] for c in ALL_COURSES}

DEPT_ALIASES = {
    "CSE": ["computer science", "cse", "computing", "data science"],
    "EEE": ["electrical", "electronic", "eee", "power systems"],
    "BUS": ["business", "management", "mba", "bba"],
    "MTH": ["mathematics", "maths", "math", "statistics"],
    "EDU": ["education", "teaching"],
}
SCHOLARSHIP_ALIASES = {
    "SCH-MERIT": ["merit"], "SCH-ACCESS": ["access grant", "need-based", "need based", "access"],
    "SCH-RA": ["research assistantship", "assistantship"], "SCH-FIRST": ["entrance award", "first-year entrance"],
}
FACULTY_NAMES = {f[1].split()[-1].lower(): f[0] for f in U.FACULTY}  # surname -> id


@dataclass
class Entities:
    student_ids: list[str] = field(default_factory=list)
    course_codes: list[str] = field(default_factory=list)
    depts: list[str] = field(default_factory=list)
    scholarships: list[str] = field(default_factory=list)
    faculty: list[str] = field(default_factory=list)

    def any(self) -> bool:
        return bool(self.student_ids or self.course_codes or self.depts or self.scholarships or self.faculty)


def extract(text: str) -> Entities:
    low = text.lower()
    e = Entities()
    e.student_ids = sorted({m.upper() for m in STUDENT_RE.findall(text)})
    e.course_codes = sorted({(a + b).upper() for a, b in COURSE_RE.findall(text) if (a + b).upper() in VALID_COURSES})
    e.depts = [d for d, al in DEPT_ALIASES.items() if any(re.search(rf"\b{re.escape(a)}\b", low) for a in al)]
    e.scholarships = [s for s, al in SCHOLARSHIP_ALIASES.items() if any(a in low for a in al)]
    e.faculty = [fid for sur, fid in FACULTY_NAMES.items() if re.search(rf"\b{re.escape(sur)}\b", low)]
    return e
