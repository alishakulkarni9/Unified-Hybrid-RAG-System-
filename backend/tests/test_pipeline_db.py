"""End-to-end tests against the seeded database (offline: provider=mock). Skipped without a DB."""
import pytest

from app.config import settings
from app.db import run_readonly

pytestmark = pytest.mark.skipif(not settings.database_url, reason="DATABASE_URL_ADMIN not set")


def ask(q):
    from app.pipeline.graph import run
    return run(q, provider="mock")


@pytest.mark.parametrize("sql", ["DELETE FROM uni.students", "UPDATE uni.fee_ledger SET amount = 0",
                                 "SELECT * FROM rag.chunks LIMIT 1", "CREATE TABLE uni.x (a int)"])
def test_db_layer_blocks_writes_and_unapproved_schemas(sql):
    with pytest.raises(Exception):
        run_readonly(sql)


def test_structured_balance_is_exact():
    r = ask("What is the outstanding fee balance for student HU2023-0142?")
    assert r["route"] == "structured" and not r["abstained"]
    sql = next(s for s in r["sources"] if s["intent"] == "student_fee_balance")
    row = dict(zip(sql["columns"], sql["rows"][0]))
    truth = run_readonly("SELECT SUM(amount) FROM fee_ledger WHERE student_id='HU2023-0142'")["rows"][0][0]
    assert row["outstanding_balance"] == truth == 1325.0


def test_unstructured_refund_cites_policy_page():
    r = ask("What percentage of tuition is refunded if I withdraw in week 2?")
    assert r["route"] == "unstructured"
    docs = [s for s in r["sources"] if s["type"] == "document"]
    assert any(s["doc_id"] == "fee-refund-policy-2026" and "75%" in s["content"] for s in docs)


def test_hybrid_eligibility_combines_records_and_policy():
    r = ask("Is student HU2023-0142 eligible for the Merit Excellence Scholarship?")
    assert r["route"] == "hybrid"
    types = {s["type"] for s in r["sources"]}
    assert "sql" in types and "document" in types
    assert any(s.get("doc_id") == "scholarship-policy-2026" for s in r["sources"])


def test_out_of_scope_abstains():
    r = ask("Who won the football world cup in 2022?")
    assert r["abstained"] and r["sources"] == []


def test_research_filter_and_graph_multihop():
    r = ask("Who wrote the federated learning paper and which courses do they teach?")
    assert any(s.get("doc_id") == "research-federated-learning" for s in r["sources"])
    graph = [t for t in r["trace"] if t["step"] == "graph_rag"]
    assert graph and graph[-1]["facts"] > 0


def test_trace_contains_every_stage():
    r = ask("Is HU2025-0310 eligible for the Access Grant?")
    steps = {t["step"] for t in r["trace"]}
    assert {"route", "structured_retrieval", "hybrid_retrieval", "evidence_grading", "generation", "verification"} <= steps
