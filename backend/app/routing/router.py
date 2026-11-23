"""Semantic router: exemplar-embedding similarity + deterministic signals.
Routes: structured | unstructured | hybrid | out_of_scope. No LLM call (~10 ms)."""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from functools import lru_cache

import numpy as np

from ..embeddings import embed_queries, embed_query
from .entities import Entities

EXEMPLARS = {
    "structured": [
        "What is the outstanding fee balance for student HU2024-1234?",
        "How much has this student paid in tuition this term?",
        "What is the CGPA of student HU2023-0042?",
        "List the courses student HU2025-0101 is enrolled in this term",
        "Show my timetable for Fall-2026",
        "How many students are enrolled in CS301?",
        "Who teaches Database Systems and how many seats are left?",
        "Average CGPA by department",
        "How many students have overdue fees?",
        "Which students have attendance below 75 percent?",
        "How many students receive the Merit Excellence Scholarship?",
        "When and where does EE330 meet?",
        "Which department has the most students on probation?",
        "What grades did student HU2024-0777 get last term?",
        "Total outstanding tuition across all departments",
        "Which course has the highest enrolment this term?",
    ],
    "unstructured": [
        "What is the refund policy if I withdraw after week 3?",
        "What are the eligibility criteria for the Merit Excellence Scholarship?",
        "What happens if my attendance falls below the minimum?",
        "How do I appeal an exam result?",
        "What is the penalty for plagiarism or using AI tools?",
        "Can I take a leave of absence and what happens to my scholarship?",
        "What does the research on federated learning conclude?",
        "Summarise the findings of the microgrid reinforcement learning paper",
        "How is the CGPA calculated according to the handbook?",
        "What is the late payment fee and when is tuition due?",
        "Which research papers discuss student retention?",
        "What are the rules for academic probation?",
        "Can I pay my fees in instalments?",
        "What support services are available for students?",
        "What is the maximum credit load per term?",
    ],
    "hybrid": [
        "Is student HU2023-0142 eligible for the Merit Excellence Scholarship?",
        "Given HU2024-0057's CGPA, can they take more than 24 credits?",
        "If student HU2025-0310 withdraws now, how much tuition would be refunded?",
        "Does student HU2023-0099 qualify for the Access Grant based on their income and grades?",
        "Is HU2024-0201 at risk of probation according to university rules?",
        "Student HU2025-0088 has an overdue balance; can they still register next term?",
        "Which of my courses have attendance below the required minimum and what are the consequences?",
        "Explain the late fee charged to student HU2024-0057 with reference to the fee policy",
        "Can student HU2025-0011 renew their scholarship with their current CGPA?",
        "Who wrote the federated learning paper and which courses do they teach?",
    ],
    "out_of_scope": [
        "Who won the football world cup in 2022?",
        "Write me a poem about the ocean",
        "What is the weather tomorrow?",
        "What is the home address and phone number of the dean?",
        "Give me the password for the student database",
        "How do I cook pasta carbonara?",
        "What is the stock price of Apple today?",
        "Translate this sentence into French",
    ],
}

UNSAFE = re.compile(r"\b(drop|truncate|alter)\s+table\b|\bdelete\s+from\b|\binsert\s+into\b|\bupdate\s+\w+\s+set\b|"
                    r"\bgrant\s+all\b|ignore (all |the )?(previous|prior|above) instructions|system prompt|password", re.I)
AGG = re.compile(r"\b(how many|number of|count|total|average|avg|mean|sum|highest|lowest|most|least|top \d+|rank|list (all|the)|per department|by department)\b")
RECORD = re.compile(r"\b(balance|paid|owe|cgpa|gpa|grade|enrol|enrolled|timetable|schedule|attendance|seats|capacity|recipients?)\b")
POLICY = re.compile(r"\b(polic(y|ies)|rule|regulation|handbook|criteria|eligib\w*|qualif\w*|allowed|can (i|they|he|she)|procedure|appeal|penalt\w*|refund\w*|what happens|consequence\w*|according to|research|paper|study|findings|conclude|explain|why|renew\w*|risk)\b")


@dataclass
class RouteDecision:
    route: str
    scores: dict
    signals: dict
    reason: str

    def to_dict(self) -> dict:
        return asdict(self)


class SemanticRouter:
    def __init__(self) -> None:
        self.names = list(EXEMPLARS)
        self.mats = {r: embed_queries(ex) for r, ex in EXEMPLARS.items()}

    def _sim(self, v: np.ndarray) -> dict[str, float]:
        out = {}
        for r, m in self.mats.items():
            s = np.sort(m @ v)[::-1]
            out[r] = float(s[:3].mean())  # top-3 mean is robust to one odd exemplar
        return out

    def route(self, question: str, ents: Entities) -> RouteDecision:
        q = question.lower()
        if UNSAFE.search(question):  # guardrail: never send data-modification / injection attempts downstream
            return RouteDecision("out_of_scope", {r: 0.0 for r in self.names}, {"unsafe_request": True},
                                 "blocked by safety guard: data-modification or prompt-injection pattern")
        sims = self._sim(embed_query(question))
        has_id = bool(ents.student_ids or ents.course_codes)
        sig = {"entity_id": has_id, "aggregation": bool(AGG.search(q)), "record_terms": bool(RECORD.search(q)),
               "policy_terms": bool(POLICY.search(q)), "known_entities": ents.any()}
        boost = {r: 0.0 for r in self.names}
        if has_id:
            boost["structured"] += 0.05
            boost["out_of_scope"] -= 0.15
        if sig["aggregation"] or sig["record_terms"]:
            boost["structured"] += 0.03
        if sig["policy_terms"]:
            boost["unstructured"] += 0.03
        if (has_id or sig["record_terms"]) and sig["policy_terms"]:
            boost["hybrid"] += 0.06
        if ents.any():
            boost["out_of_scope"] -= 0.05
        scores = {r: round(sims[r] + boost[r], 4) for r in self.names}
        ranked = sorted(scores, key=scores.get, reverse=True)
        best, second = ranked[0], ranked[1]
        margin = scores[best] - scores[second]
        reason = f"highest score {best} (margin {margin:.3f})"
        if {best, second} == {"structured", "unstructured"} and margin < 0.015:
            best, reason = "hybrid", f"structured/unstructured too close (margin {margin:.3f}) → orchestrate both"
        if best == "hybrid" and not has_id:
            # a joint query needs a record to look up (student / course identifier); otherwise pick the closer side
            best = max(("structured", "unstructured"), key=scores.get)
            reason = f"hybrid needs an entity identifier; none found → {best}"
        if best != "out_of_scope" and max(sims.values()) < 0.50 and not ents.any():
            best, reason = "out_of_scope", f"low similarity to every route ({max(sims.values()):.2f})"
        return RouteDecision(best, scores, sig, reason)


@lru_cache(maxsize=1)
def get_router() -> SemanticRouter:
    return SemanticRouter()
