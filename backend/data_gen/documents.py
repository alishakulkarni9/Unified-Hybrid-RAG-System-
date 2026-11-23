"""Generates the unstructured corpus (policy PDFs + research papers) with PyMuPDF's Story API.
All figures are rendered from university.py so documents and database agree."""
from __future__ import annotations

import json
from pathlib import Path

import pymupdf as fitz

from . import university as U

CSS = """
body { font-family: sans-serif; font-size: 10.5pt; line-height: 1.4; }
h1 { font-size: 18pt; color: #1e3a5f; margin-bottom: 2pt; }
h2 { font-size: 13pt; color: #1e3a5f; margin-top: 12pt; }
.meta { color: #555; font-size: 9pt; }
table { border-collapse: collapse; margin: 6pt 0; }
th, td { border: 1px solid #444; padding: 3pt 6pt; font-size: 9.5pt; }
th { background: #dde6f0; }
"""


def _table(headers: list[str], rows: list[list]) -> str:
    h = "".join(f"<th>{x}</th>" for x in headers)
    b = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f"<table><tr>{h}</tr>{b}</table>"


def _money(x: float) -> str:
    return f"${x:,.2f}"


def handbook() -> str:
    grade_rows = [[l, f"{p:.2f}", f"{m}+" if m else "below 50"] for l, p, m in U.GRADE_SCALE]
    return f"""
<h1>{U.UNIVERSITY} Student Handbook 2026–27</h1>
<p class="meta">Office of the Registrar · Effective from the Fall-2026 term · Applies to all undergraduate and postgraduate students</p>
<h2>1. Welcome and Scope</h2>
<p>This handbook sets out the academic regulations of {U.UNIVERSITY}. It applies to every registered student. Where this handbook and a programme-specific regulation conflict, the programme regulation prevails only if it has been approved by the Academic Senate.</p>
<h2>2. Registration and Credit Load</h2>
<p>Students register for courses through the student portal before the first teaching day of each term. A full-time student normally carries 24 credits per term (four 6-credit courses). The maximum load is {U.MAX_CREDITS_PER_TERM} credits per term; exceeding it requires written approval from the Head of Department and is only granted to students with a CGPA of 3.30 or higher. Part-time students carry between 6 and 12 credits per term.</p>
<p>Courses may be added or dropped without academic penalty until the end of week 2 of the term. A course dropped after week 2 is recorded as a withdrawal (W) on the transcript and does not affect the CGPA. No course may be dropped after week 10.</p>
<h2>3. Attendance</h2>
<p>Students must attend at least {U.MIN_ATTENDANCE}% of scheduled lectures, tutorials and laboratory sessions in each course. A student whose attendance falls below {U.MIN_ATTENDANCE}% receives a formal attendance warning and may be barred from the final examination of that course by the course leader. Absences supported by medical certificates submitted within five working days are excluded from the calculation.</p>
<h2>4. Grading Scale</h2>
<p>Course results are reported as letter grades. Grade points are used to compute the Cumulative Grade Point Average (CGPA), weighted by course credits.</p>
{_table(["Letter grade", "Grade points", "Marks"], grade_rows)}
<p>The CGPA is the credit-weighted mean of grade points over all completed courses. Withdrawn courses (W) are excluded.</p>
<h2>5. Academic Standing and Probation</h2>
<p>A student is in good standing when the CGPA is 2.00 or higher. A student whose CGPA falls below 2.00 at the end of any term is placed on academic probation. Students on probation may register for at most 18 credits and must meet an academic adviser at least twice during the term. A student who remains below 2.00 for two consecutive terms may be required to withdraw from the programme.</p>
<h2>6. Examinations and Appeals</h2>
<p>Final examinations are held in weeks 15 and 16. A student may request a re-mark of a final examination within 10 working days of results being published; the re-mark fee is $40, refunded if the grade changes. Academic appeals are submitted to the Faculty Appeals Committee, whose decision is final within the university.</p>
<h2>7. Leave of Absence</h2>
<p>A student may apply for a leave of absence of up to two consecutive terms for medical, family or financial reasons. Students on leave are not charged tuition for the terms of leave and do not hold scholarships during that period; scholarships resume on return if eligibility criteria are still met.</p>
<h2>8. Student Support</h2>
<p>The Student Success Centre in Marlow House offers academic advising, peer tutoring and wellbeing services. International students should contact the Global Office for visa-related enquiries. Accessibility adjustments for examinations must be requested at least three weeks before the examination period.</p>
"""


def fee_policy() -> str:
    prog_rows = [[p[1], p[3], f"{p[4]} years", _money(p[5]), _money(p[5] / 2)] for p in U.PROGRAMMES]
    refund_rows = [[w, f"{pct}%"] for w, pct in U.REFUND_SCHEDULE]
    return f"""
<h1>Tuition Fee, Payment and Refund Policy 2026–27</h1>
<p class="meta">Finance Office · Policy FIN-04 · Approved by the University Council, June 2026</p>
<h2>1. Tuition Fees</h2>
<p>Tuition is charged per term at half of the annual programme fee. Part-time students are charged 50% of the full-time term fee. Fees for 2026–27 are listed below in US dollars.</p>
{_table(["Programme", "Level", "Duration", "Annual tuition", "Per term (full-time)"], prog_rows)}
<h2>2. Payment Deadlines</h2>
<p>Term invoices are issued three weeks before the term begins. Payment is due 22 days after the first teaching day of the term. For the Fall-2026 term the payment due date is 15 September 2026. Students may pay in full or apply for an instalment plan (section 4).</p>
<h2>3. Late Payment</h2>
<p>A late payment fee of {_money(U.LATE_FEE)} is applied once per term to any account with an unpaid balance after the due date. Students with an overdue balance may not register for the following term, cannot receive official transcripts, and are not eligible for merit-based scholarships until the balance is cleared.</p>
<h2>4. Instalment Plans</h2>
<p>Students may split the term fee into three equal monthly instalments by applying to the Finance Office before the due date. An instalment plan carries an administration charge of $25. Missing an instalment cancels the plan and the full remaining balance becomes due immediately.</p>
<h2>5. Refunds on Withdrawal</h2>
<p>Students who withdraw from the university during a term receive a partial refund of the tuition charged for that term according to the schedule below. Refunds are calculated from the date the withdrawal form is received by the Registrar, not the last date of attendance.</p>
{_table(["Withdrawal date", "Tuition refunded"], refund_rows)}
<p>Scholarship credits applied to a withdrawn term are reversed before the refund is calculated. Refunds are paid to the original payment method within 20 working days. Dropping an individual course does not change the term fee for full-time students.</p>
<h2>6. Financial Hardship</h2>
<p>Students experiencing unexpected financial hardship may apply to the Hardship Fund for an emergency grant of up to $1,500 per academic year. Applications are assessed within 10 working days.</p>
"""


def scholarship_policy() -> str:
    rows = [[s[1], s[2].title(), _money(s[3]), f"{s[4]:.2f}" if s[4] else "n/a"] for s in U.SCHOLARSHIPS]
    return f"""
<h1>Scholarships and Financial Awards Policy 2026</h1>
<p class="meta">Scholarships Committee · Policy SCH-01 · Applies from the Fall-2026 assessment round</p>
<h2>1. Overview</h2>
<p>{U.UNIVERSITY} offers four institutional awards. Awards are assessed each fall term, paid as credits against tuition in two equal term instalments, and are not exchangeable for cash. A student may hold more than one award, but total awards may not exceed annual tuition.</p>
{_table(["Award", "Type", "Annual amount", "Minimum CGPA"], rows)}
<h2>2. Merit Excellence Scholarship</h2>
<p>The Merit Excellence Scholarship recognises outstanding academic achievement. To be eligible a student must: (a) have a CGPA of at least 3.60 at the time of assessment; (b) be enrolled full-time; (c) be in the second year of study or later; (d) have no overdue fee balance on their account; and (e) have no upheld academic integrity violation. The award is worth $4,000 per year. Renewal requires maintaining a CGPA of at least 3.50. Students whose only barrier is an overdue balance may be reconsidered once the balance is cleared, provided this occurs before 30 November.</p>
<h2>3. Halvorsen Access Grant</h2>
<p>The Access Grant supports students from lower-income households. Eligibility: annual household income below {_money(U.ACCESS_INCOME_CAP)}, full-time enrolment, and a CGPA of at least 2.50 (first-year students without a CGPA are eligible on income alone). The grant is worth $3,000 per year and is renewable annually subject to income reassessment.</p>
<h2>4. Graduate Research Assistantship</h2>
<p>Research Assistantships are available to postgraduate students in their second year with a CGPA of at least 3.30. Assistants contribute up to 10 hours per week to a faculty research project and receive $6,000 per year as a tuition credit. Priority is given to students whose dissertation aligns with an active departmental research grant.</p>
<h2>5. First-Year Entrance Award</h2>
<p>The Entrance Award of $1,500 is offered to selected first-year undergraduates on the basis of admission scores. No application is required; recipients are notified with their offer letter.</p>
<h2>6. Suspension and Appeals</h2>
<p>Awards are suspended if a student takes a leave of absence, falls below the renewal CGPA, or is found responsible for an academic integrity violation. Appeals against scholarship decisions must be lodged with the Scholarships Committee within 15 working days of notification.</p>
"""


def integrity_policy() -> str:
    return f"""
<h1>Academic Integrity Policy</h1>
<p class="meta">Academic Senate · Policy ACAD-07 · Revised 2025</p>
<h2>1. Principles</h2>
<p>{U.UNIVERSITY} expects all work submitted for assessment to be the student's own. Plagiarism, collusion, contract cheating, fabrication of data and unauthorised use of generative AI tools are breaches of academic integrity.</p>
<h2>2. Use of Generative AI</h2>
<p>Generative AI tools may be used only where the assessment brief explicitly permits it. Where permitted, students must declare the tool used and describe how it contributed to the work. Undeclared AI-generated content is treated as plagiarism.</p>
<h2>3. Penalties</h2>
<p>A first minor offence normally results in a mark of zero for the assessment and mandatory attendance at an academic skills workshop. A second offence or any serious offence (including contract cheating) results in failure of the course and may lead to suspension. All upheld violations are recorded and make the student ineligible for merit-based scholarships for the following academic year.</p>
<h2>4. Process</h2>
<p>Suspected breaches are reported to the Academic Integrity Officer, who notifies the student within 10 working days. Students may respond in writing and may be accompanied by a representative of the Students' Union at any hearing.</p>
"""


PAPERS = [
    dict(doc_id="research-federated-learning", dept="CSE", year=2026,
         title="Federated Learning for Privacy-Preserving Prediction of Student Attrition",
         authors=["Prof. Priya Raman", "Dr. Tomas Novak"],
         abstract="Universities hold sensitive student data across separate systems. We study federated learning to predict first-year attrition across five faculties without centralising raw records. A federated gradient-boosted model reaches an AUC of 0.87, within 0.02 of a centralised baseline, while differential privacy with epsilon 3.0 reduces AUC by only 0.03.",
         sections=[("Method", "Each faculty trains locally on attendance, assessment and engagement features. Model updates are combined using secure aggregation so that the coordinating server never observes an individual faculty's gradients. We compare FedAvg, FedProx and a federated gradient-boosting variant."),
                   ("Results", "The federated gradient-boosting model achieved the best trade-off. Attendance below 75% in the first six weeks was the single strongest predictor of attrition."),
                   ("Conclusion", "Federated learning makes institution-wide early-warning models feasible under strict data-protection constraints. Future work will integrate the model with the student success advising workflow.")],
         table=(["Model", "AUC", "Privacy"], [["Centralised XGBoost", "0.89", "none"], ["FedAvg MLP", "0.82", "secure aggregation"], ["Federated GBDT", "0.87", "secure aggregation"], ["Federated GBDT + DP", "0.84", "epsilon = 3.0"]])),
    dict(doc_id="research-microgrid-rl", dept="EEE", year=2025,
         title="Reinforcement Learning Control for Campus Microgrids with Battery Storage",
         authors=["Prof. Daniel Okafor", "Dr. Mei Lin Zhou"],
         abstract="We deploy a soft actor-critic controller on the campus microgrid combining 1.2 MW of solar generation and a 2 MWh battery. Over a 12-month trial the controller reduced grid electricity costs by 18.4% and peak demand by 11% compared with a rule-based controller.",
         sections=[("Method", "The controller observes forecast solar output, battery state of charge, time-of-use tariffs and building load, and chooses battery charge and discharge set-points every 15 minutes. Safety constraints are enforced by a projection layer."),
                   ("Results", "Savings were largest in summer months. The controller learned to pre-charge the battery before evening tariff peaks."),
                   ("Conclusion", "Learning-based control is practical for medium-scale microgrids when combined with hard safety constraints.")],
         table=(["Controller", "Cost reduction", "Peak reduction"], [["Rule-based", "baseline", "baseline"], ["Model predictive control", "14.9%", "9.0%"], ["Soft actor-critic", "18.4%", "11.0%"]])),
    dict(doc_id="research-active-learning", dept="EDU", year=2026,
         title="Active Learning Pedagogy and First-Year Retention: A Quasi-Experimental Study",
         authors=["Prof. Elena Varga", "Dr. Grace Mwangi"],
         abstract="We compare first-year cohorts taught with structured active learning against traditional lecture formats in six gateway courses. Active learning sections showed a 7.2 percentage point higher retention into second year and a 0.31 higher mean grade point, with the largest gains for first-generation students.",
         sections=[("Method", "Sections were assigned to active learning or lecture formats by timetable availability. We used propensity-score matching on prior attainment and demographic variables."),
                   ("Results", "Retention gains were consistent across faculties. Students in active learning sections also reported higher sense of belonging."),
                   ("Conclusion", "We recommend that gateway courses adopt at least 40% active learning time, supported by instructor training.")],
         table=(["Outcome", "Lecture", "Active learning"], [["Retention to year 2", "81.5%", "88.7%"], ["Mean grade point", "2.74", "3.05"], ["Belonging score (1-5)", "3.2", "3.8"]])),
]


def paper_html(p: dict) -> str:
    secs = "".join(f"<h2>{i + 2}. {t}</h2><p>{body}</p>" for i, (t, body) in enumerate(p["sections"]))
    return f"""
<h1>{p['title']}</h1>
<p class="meta">{', '.join(p['authors'])} · {dict((d[0], d[1]) for d in U.DEPARTMENTS)[p['dept']]}, {U.UNIVERSITY} · {p['year']}</p>
<h2>1. Abstract</h2><p>{p['abstract']}</p>
{secs}
<p><b>Table 1. Main results.</b></p>
{_table(*p['table'])}
"""


def write_pdf(html: str, path: Path) -> None:
    story = fitz.Story(html=html, user_css=CSS)
    writer = fitz.DocumentWriter(str(path))
    mediabox = fitz.paper_rect("a4")
    where = mediabox + (50, 50, -50, -50)
    more = True
    while more:
        dev = writer.begin_page(mediabox)
        more, _ = story.place(where)
        story.draw(dev)
        writer.end_page()
    writer.close()


def generate(out_dir: Path) -> list[dict]:
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = [
        dict(doc_id="student-handbook-2026", title="Student Handbook 2026–27", doc_type="handbook",
             dept=None, year=2026, html=handbook()),
        dict(doc_id="fee-refund-policy-2026", title="Tuition Fee, Payment and Refund Policy 2026–27",
             doc_type="policy", dept=None, year=2026, html=fee_policy()),
        dict(doc_id="scholarship-policy-2026", title="Scholarships and Financial Awards Policy 2026",
             doc_type="policy", dept=None, year=2026, html=scholarship_policy()),
        dict(doc_id="academic-integrity-policy", title="Academic Integrity Policy", doc_type="policy",
             dept=None, year=2025, html=integrity_policy()),
    ] + [dict(doc_id=p["doc_id"], title=p["title"], doc_type="research", dept=p["dept"], year=p["year"],
              authors=p["authors"], html=paper_html(p)) for p in PAPERS]
    out = []
    for m in manifest:
        path = out_dir / f"{m['doc_id']}.pdf"
        write_pdf(m.pop("html"), path)
        m["file"] = path.name
        out.append(m)
    (out_dir / "manifest.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    return out
