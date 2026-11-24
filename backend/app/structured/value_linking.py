"""Value linking (entity grounding for Text-to-SQL): map mentions in the question to exact database keys
before the LLM writes SQL, e.g. 'Computer Science' -> departments.dept_id = 'CSE',
'Aarav Sharma' -> students.student_id = 'HU2023-0142', 'Prof. Raman' -> faculty.faculty_id = 'F-CSE-01'.
Catalogues are read once from the database; matching is deterministic and done in Python, so question
text is never interpolated into SQL here. Ambiguous names are reported, never silently resolved."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache

from ..db import query
from ..routing.entities import DEPT_ALIASES, Entities

HONORIFICS = re.compile(r"^(prof\.?|dr\.?|mr\.?|ms\.?|mrs\.?)\s+", re.I)


@dataclass
class Link:
    mention: str
    table: str
    column: str
    value: str
    label: str

    def hint(self) -> str:
        return f"'{self.mention}' -> {self.table}.{self.column} = '{self.value}' ({self.label})"


@dataclass
class LinkedValues:
    links: list[Link] = field(default_factory=list)
    ambiguous: list[str] = field(default_factory=list)

    @property
    def tables(self) -> list[str]:
        return list(dict.fromkeys(link.table for link in self.links))

    def hints(self) -> str:
        lines = [link.hint() for link in self.links] + [f"AMBIGUOUS: {a}" for a in self.ambiguous]
        return "\n".join(f"- {x}" for x in lines) if lines else "- (none)"

    def to_dict(self) -> dict:
        return {"links": [link.__dict__ for link in self.links], "ambiguous": self.ambiguous}


@lru_cache(maxsize=1)
def _catalogue() -> dict:
    return {
        "departments": query("SELECT dept_id, name FROM uni.departments"),
        "programmes": query("SELECT programme_id, name FROM uni.programmes"),
        "faculty": query("SELECT faculty_id, full_name FROM uni.faculty"),
        "courses": query("SELECT course_code, title FROM uni.courses"),
        "scholarships": query("SELECT scholarship_id, name || ', award_type ' || award_type FROM uni.scholarships"),
        "students": query("SELECT student_id, first_name || ' ' || last_name FROM uni.students"),
    }


def _has(low: str, phrase: str) -> bool:
    return bool(phrase) and re.search(rf"(?<![\w-]){re.escape(phrase.lower())}(?![\w-])", low) is not None


def link_values(question: str, ents: Entities) -> LinkedValues:
    low = question.lower()
    cat = _catalogue()
    out = LinkedValues()
    seen: set[tuple[str, str]] = set()

    def add(mention, table, col, value, label):
        if (table, value) not in seen:
            seen.add((table, value))
            out.links.append(Link(mention, table, col, value, label))

    for sid in ents.student_ids:
        name = next((n for i, n in cat["students"] if i == sid), None)
        if name:
            add(sid, "students", "student_id", sid, name)
    by_name: dict[str, list[str]] = {}
    for sid, name in cat["students"]:
        by_name.setdefault(name.lower(), []).append(sid)
    for name, ids in by_name.items():
        if _has(low, name):
            if len(ids) == 1:
                add(name.title(), "students", "student_id", ids[0], name.title())
            else:
                out.ambiguous.append(f"'{name.title()}' matches {len(ids)} students: {', '.join(sorted(ids))}")

    names = dict(cat["departments"])
    for did, name in cat["departments"]:
        if _has(low, name) or did in ents.depts:
            mention = name if _has(low, name) else next((a for a in DEPT_ALIASES.get(did, []) if _has(low, a)), did)
            add(mention, "departments", "dept_id", did, names[did])
    for pid, name in cat["programmes"]:
        if _has(low, name) or re.search(rf"\b{re.escape(pid)}\b", question):
            add(name, "programmes", "programme_id", pid, name)
    for fid, full in cat["faculty"]:
        bare = HONORIFICS.sub("", full)
        surname = bare.split()[-1]
        if _has(low, bare) or _has(low, surname):
            add(full, "faculty", "faculty_id", fid, full)
    for code, title in cat["courses"]:
        if code in ents.course_codes or (len(title) > 8 and _has(low, title)):
            add(code if code in ents.course_codes else title, "courses", "course_code", code, title)
    for sch, label in cat["scholarships"]:
        name = label.split(", award_type")[0]
        if sch in ents.scholarships or _has(low, name):
            add(name, "scholarships", "scholarship_id", sch, label)
    return out
