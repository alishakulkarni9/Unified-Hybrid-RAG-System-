"""Pure unit tests: grounding verifier, table-to-text, entity extraction, template matching."""
from app.ingestion.chunker import table_to_text as pdf_table_to_text
from app.pipeline.graph import normalise_answer
from app.pipeline.grounding import check_grounding
from app.routing.entities import extract
from app.structured.service import table_to_text
from app.structured.templates import match_templates


def test_grounding_accepts_exact_and_derived_numbers():
    ev = ["current_term_tuition: 4,900.00", "Week 2; Tuition refunded: 75%."]
    ok = check_grounding("Refund = $4,900.00 x 75% = **$3,675.00** [S1][D1]", ev)
    assert ok["grounded"] and 3675.0 in ok["derived"]


def test_grounding_flags_invented_numbers():
    res = check_grounding("The balance is $9,999.00 [S1]", ["outstanding_balance: 1,325.00"])
    assert not res["grounded"] and 9999.0 in res["unsupported"]


def test_grounding_ignores_ids_and_citations():
    res = check_grounding("Student HU2023-0142 in CS301 for Fall-2026 [S1] owes $1,325.00", ["1325.00"])
    assert res["grounded"]


def test_citation_normalisation():
    assert normalise_answer("Paid 【S1】 by HU2025‑0310") == "Paid [S1] by HU2025-0310"


def test_sql_table_to_text_single_and_multi_row():
    assert table_to_text(["a", "b"], [[1.5, "x"]]) == "a: 1.50; b: x"
    md = table_to_text(["dept", "n"], [["CSE", 3], ["EEE", 2]])
    assert md.startswith("| dept | n |") and "(2 rows)" in md


def test_pdf_table_serialised_with_headers_per_row():
    out = pdf_table_to_text([["Withdrawal date", "Refund"], ["Week 1", "90%"], ["Week 2", "75%"]])
    assert "Withdrawal date: Week 2; Refund: 75%." in out[0]


def test_entity_extraction():
    e = extract("Is HU2023-0142 in cs301 eligible for the merit scholarship? Ask Prof Raman (computer science)")
    assert e.student_ids == ["HU2023-0142"] and e.course_codes == ["CS301"]
    assert e.scholarships == ["SCH-MERIT"] and e.depts == ["CSE"] and e.faculty == ["F-CSE-01"]


def test_template_matching():
    ids = lambda q: [t.id for t, _ in match_templates(q, extract(q))]  # noqa: E731
    assert ids("What is the outstanding balance for HU2023-0142?")[0] == "student_fee_balance"
    assert ids("When does EE330 meet?") == ["course_timetable"]
    assert ids("How many students have overdue fees?") == ["outstanding_by_dept"]
    assert ids("Which course has the most students enrolled?") == ["course_enrolment_ranking"]
    assert ids("What is the refund policy?") == []
