"""Seeded, reproducible generator for the relational data (students, fees, enrolments ...)."""
from __future__ import annotations

import random
from datetime import date, time, timedelta

from faker import Faker

from . import university as U

TODAY = date(2026, 11, 23)  # fixed "as of" date keeps outputs reproducible


def _d(s: str) -> date:
    return date.fromisoformat(s)


def _letter(mark: int) -> tuple[str, float]:
    for letter, pts, lo in U.GRADE_SCALE:
        if mark >= lo:
            return letter, pts
    return "F", 0.0


def generate(seed: int = 42, n_students: int = 300) -> dict[str, list[tuple]]:
    rng = random.Random(seed)
    rng2 = random.Random(seed + 1)  # isolated stream for later additions (keeps seeded values stable)
    fake = Faker("en_GB")
    Faker.seed(seed)

    prog = {p[0]: p for p in U.PROGRAMMES}
    courses = {c[0]: c for c in U.COURSES}
    data: dict[str, list[tuple]] = {k: [] for k in
        ["departments", "programmes", "faculty", "courses", "students", "enrolments",
         "fee_ledger", "timetable", "scholarships", "scholarship_awards"]}

    data["departments"] = list(U.DEPARTMENTS)
    data["programmes"] = list(U.PROGRAMMES)
    data["faculty"] = [(f[0], f[1], f[2], f[3], f[4],
                        f[1].split()[-1].lower() + "@halvorsen.edu") for f in U.FACULTY]
    data["courses"] = list(U.COURSES) + list(U.PROJECT_COURSES)
    data["scholarships"] = list(U.SCHOLARSHIPS)

    # ---------- students ----------
    specs: list[dict] = []
    used: set[str] = set(U.DEMO_STUDENTS)
    for sid, d in U.DEMO_STUDENTS.items():
        specs.append(dict(sid=sid, first=d["first"], last=d["last"], programme=d["programme"],
                          year=int(sid[2:6]), ability=d["ability"], income=d["income"],
                          mode=d["mode"], overdue=d["overdue"], demo=True))
    prog_ids = [p[0] for p in U.PROGRAMMES]
    weights = [14, 6, 10, 4, 12, 6, 7, 4, 8, 3]
    while len(specs) < n_students:
        pid = rng.choices(prog_ids, weights)[0]
        dur = prog[pid][4]
        years = [y for y in (2023, 2024, 2025, 2026) if 2026 - y + 1 <= dur]
        year = rng.choice(years)
        sid = f"HU{year}-{rng.randint(1, 9999):04d}"
        if sid in used:
            continue
        used.add(sid)
        specs.append(dict(sid=sid, first=fake.first_name(), last=fake.last_name(), programme=pid, year=year,
                          ability=min(3.98, max(1.5, rng.gauss(3.05, 0.5))),
                          income=round(min(180000, max(14000, rng.lognormvariate(11.15, 0.45))), -2),
                          mode="full_time" if rng.random() < 0.9 else "part_time",
                          overdue=None, demo=False))

    enrol_id = 0
    current_enrol_count: dict[str, int] = {}
    for s in specs:
        p = prog[s["programme"]]
        dept, level = p[2], p[3]
        start_idx = U.TERMS.index(f"Fall-{s['year']}")
        attended = U.TERMS[start_idx:]
        on_leave = (not s["demo"]) and rng.random() < 0.03
        pool_own = [c for c in courses.values() if c[2] == dept and c[4] == level]
        pool_other = [c for c in courses.values() if c[2] != dept and c[4] == level]
        taken: set[str] = set()
        completed: list[tuple[int, float]] = []
        rows = []
        for term in attended[-5:]:  # last 4 past terms + current
            is_current = term == U.CURRENT_TERM
            if is_current and on_leave:
                continue
            n = (4 if s["mode"] == "full_time" else 2) if is_current else 3
            cands = [c for c in pool_own if c[0] not in taken]
            rng.shuffle(cands)
            pick = cands[: max(1, n - 1)]
            others = [c for c in pool_other if c[0] not in taken]
            rng.shuffle(others)
            pick += others[: n - len(pick)]
            for c in pick:
                taken.add(c[0])
                enrol_id += 1
                if is_current:
                    status = "dropped" if rng.random() < 0.03 else "enrolled"
                    att = round(min(100, max(40, rng.gauss(86, 9))), 1)
                    rows.append((enrol_id, s["sid"], c[0], term, status, None, None, att))
                    if status == "enrolled":
                        current_enrol_count[c[0]] = current_enrol_count.get(c[0], 0) + 1
                else:
                    pts_noisy = s["ability"] + rng.gauss(0, 0.3)
                    mark = int(min(99, max(30, round(25 + 15 * pts_noisy + rng.gauss(0, 2)))))
                    letter, pts = _letter(mark)
                    completed.append((c[3], pts))
                    att = round(min(100, max(55, rng.gauss(89, 6))), 1)
                    rows.append((enrol_id, s["sid"], c[0], term, "completed", letter, pts, att))
            if is_current and level == "PG" and len(pick) < n:  # PG pool exhausted -> research project
                proj = next(c for c in U.PROJECT_COURSES if c[2] == dept)
                enrol_id += 1
                rows.append((enrol_id, s["sid"], proj[0], term, "enrolled", None, None,
                             round(min(100, max(60, rng2.gauss(90, 6))), 1)))
                current_enrol_count[proj[0]] = current_enrol_count.get(proj[0], 0) + 1
        data["enrolments"] += rows
        credits = sum(cr for cr, _ in completed)
        cgpa = round(sum(cr * pt for cr, pt in completed) / credits, 2) if credits else None
        status = "on_leave" if on_leave else ("probation" if cgpa is not None and cgpa < 2.0 else "active")
        s.update(cgpa=cgpa, status=status, attended=attended, dept=dept, level=level,
                 yos=2026 - s["year"] + 1, on_leave=on_leave)
        email = f"{s['first'].lower()}.{s['last'].lower()}@student.halvorsen.edu".replace(" ", "")
        data["students"].append((s["sid"], s["first"], s["last"], email, s["programme"], dept, s["year"],
                                 s["yos"], status, s["mode"], cgpa, s["income"]))

    # ---------- scholarships (assessed for the current term) ----------
    award_id = 0
    credits_by_student: dict[str, float] = {}
    for s in specs:
        if s["on_leave"]:
            continue
        awards = []
        cg = s["cgpa"]
        if (cg is not None and cg >= 3.60 and s["mode"] == "full_time" and s["yos"] >= 2
                and not s["overdue"] and s["sid"] != "HU2024-0057"):
            awards.append(("SCH-MERIT", 4000.0))
        if s["income"] < U.ACCESS_INCOME_CAP and (cg is None or cg >= 2.5) and s["mode"] == "full_time" \
                and s["sid"] != "HU2025-0310":
            awards.append(("SCH-ACCESS", 3000.0))
        if s["level"] == "PG" and cg is not None and cg >= 3.30 and s["yos"] >= 2 and s["sid"] != "HU2025-0088":
            awards.append(("SCH-RA", 6000.0))
        if s["yos"] == 1 and s["level"] == "UG" and rng.random() < 0.15:
            awards.append(("SCH-FIRST", 1500.0))
        for sch, amt in awards:
            award_id += 1
            data["scholarship_awards"].append((award_id, s["sid"], sch, U.CURRENT_TERM, amt, "active"))
            credits_by_student[s["sid"]] = credits_by_student.get(s["sid"], 0) + amt / 2

    # ---------- fee ledger ----------
    txn = 0
    for s in specs:
        annual = prog[s["programme"]][5]
        for term in s["attended"]:
            if term == U.CURRENT_TERM and s["on_leave"]:
                continue
            start = _d(U.TERM_START[term])
            due = start + timedelta(days=22)
            charge = round(annual / 2 * (1 if s["mode"] == "full_time" else 0.5), 2)
            txn += 1
            data["fee_ledger"].append((txn, s["sid"], term, start - timedelta(days=21), due, "tuition_charge",
                                       f"Tuition {term}", charge))
            owed = charge
            if term == U.CURRENT_TERM and s["sid"] in credits_by_student:
                cr = credits_by_student[s["sid"]]
                txn += 1
                data["fee_ledger"].append((txn, s["sid"], term, start, None, "scholarship_credit",
                                           f"Scholarship credit {term}", -cr))
                owed -= cr
            if term != U.CURRENT_TERM:
                late = rng.random() < 0.1
                pay_date = due + timedelta(days=rng.randint(5, 30)) if late else due - timedelta(days=rng.randint(0, 14))
                if late:
                    txn += 1
                    data["fee_ledger"].append((txn, s["sid"], term, due + timedelta(days=1), None, "late_fee",
                                               "Late payment fee", U.LATE_FEE))
                    owed += U.LATE_FEE
                txn += 1
                data["fee_ledger"].append((txn, s["sid"], term, pay_date, None, "payment", "Payment received", -round(owed, 2)))
                continue
            # current term behaviour
            if s["demo"]:
                behaviour = "partial" if s["overdue"] else "full"
            else:
                r = rng.random()
                behaviour = "full" if r < 0.72 else ("partial" if r < 0.92 else "none")
            if behaviour == "full":
                paid = owed
            elif behaviour == "partial":
                paid = 6000.0 if s["sid"] == "HU2023-0142" else round(owed * rng.uniform(0.4, 0.9), -1)
            else:
                paid = 0.0
            if paid > 0:
                txn += 1
                data["fee_ledger"].append((txn, s["sid"], term, due - timedelta(days=rng.randint(1, 10)), None,
                                           "payment", "Payment received", -round(paid, 2)))
            if owed - paid > 0.005 and TODAY > due:
                txn += 1
                data["fee_ledger"].append((txn, s["sid"], term, due + timedelta(days=1), None, "late_fee",
                                           "Late payment fee", U.LATE_FEE))

    # ---------- timetable (current term) ----------
    patterns = [("Monday", "Wednesday"), ("Tuesday", "Thursday"), ("Wednesday", "Friday")]
    starts = [time(9, 0), time(10, 30), time(13, 0), time(14, 30), time(16, 0)]
    building = {d[0]: d[3] for d in U.DEPARTMENTS}
    slot = 0
    for c in U.COURSES:
        if c[0] not in current_enrol_count:
            continue
        days = rng.choice(patterns)
        st = rng.choice(starts)
        room = f"{building[c[2]]} {rng.randint(1, 4)}{rng.randint(0, 2)}{rng.randint(1, 9)}"
        for day in days:
            slot += 1
            end = (datetime_add(st, 90))
            data["timetable"].append((slot, c[0], U.CURRENT_TERM, day, st, end, room, "lecture"))
        if c[2] in ("CSE", "EEE"):
            slot += 1
            lst = rng.choice([time(14, 0), time(15, 0)])
            data["timetable"].append((slot, c[0], U.CURRENT_TERM, "Friday", lst, datetime_add(lst, 120),
                                      f"{building[c[2]]} Lab {rng.randint(1, 6)}", "lab"))
    for c in U.PROJECT_COURSES:  # weekly supervision slot for project courses (isolated RNG)
        if c[0] in current_enrol_count:
            slot += 1
            st = rng2.choice([time(10, 0), time(14, 0)])
            data["timetable"].append((slot, c[0], U.CURRENT_TERM, rng2.choice(["Tuesday", "Thursday"]), st,
                                      datetime_add(st, 60), f"{building[c[2]]} Seminar Room", "supervision"))
    return data


def datetime_add(t: time, minutes: int) -> time:
    total = t.hour * 60 + t.minute + minutes
    return time(total // 60, total % 60)


TABLE_COLUMNS = {
    "departments": ["dept_id", "name", "head_of_dept", "building"],
    "programmes": ["programme_id", "name", "dept_id", "level", "duration_years", "annual_tuition"],
    "faculty": ["faculty_id", "full_name", "dept_id", "title", "research_area", "email"],
    "courses": ["course_code", "title", "dept_id", "credits", "level", "faculty_id", "capacity", "description"],
    "students": ["student_id", "first_name", "last_name", "email", "programme_id", "dept_id", "enrolment_year",
                 "year_of_study", "status", "study_mode", "cgpa", "household_income"],
    "enrolments": ["enrolment_id", "student_id", "course_code", "term", "status", "grade_letter", "grade_points",
                   "attendance_pct"],
    "fee_ledger": ["txn_id", "student_id", "term", "txn_date", "due_date", "txn_type", "description", "amount"],
    "timetable": ["slot_id", "course_code", "term", "day_of_week", "start_time", "end_time", "room", "session_type"],
    "scholarships": ["scholarship_id", "name", "award_type", "annual_amount", "min_cgpa", "policy_section"],
    "scholarship_awards": ["award_id", "student_id", "scholarship_id", "term", "amount", "status"],
}
LOAD_ORDER = list(TABLE_COLUMNS)
