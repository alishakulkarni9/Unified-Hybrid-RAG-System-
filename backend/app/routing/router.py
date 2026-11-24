"""Semantic router: exemplar-embedding similarity + deterministic signals.
Routes: structured | unstructured | hybrid | out_of_scope. No LLM call (~10 ms)."""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from functools import lru_cache

import numpy as np

from ..embeddings import embed_queries, embed_query
from .entities import Entities, extract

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
POLICY = re.compile(r"\b(polic(y|ies)|rule|regulation|handbook|criteria|eligib\w*|qualif\w*|allowed|can (i|they|he|she|a student|students)|"
                    r"procedure|appeal|penalt\w*|refund\w*|withdraw\w*|get back|apply|what happens|consequence\w*|according to|"
                    r"research|paper|study|findings|conclude|explain|why|renew\w*|risk|maximum|minimum)\b")
# Natural, ID-free phrasing (added after measuring 73.7% on eval/routing_natural.json):
FIRST_PERSON = re.compile(r"\b(i|i'm|im|i've|me|my|mine)\b")
# the student STATES facts about themselves ("I'm a third-year CS student with a 3.8 GPA", "my CGPA is 2.9",
# "I paid $4,900"). Hypotheticals ("if I withdraw in week 2", "if my CGPA drops below 2.00") are policy questions.
STATED_FACT = re.compile(
    r"\b(i'?m|i am)\b[^.?;]*\b(student|year|\d)|"                       # I'm a third-year student / I'm in year 2
    r"\bmy\s+\w+(\s+\w+)?\s+(is|are|was)\s+(about\s+|around\s+)?[$\d]|"  # my CGPA is 2.9 / my household income is $30,000
    r"\bi\s+(paid|have|earn|got|scored|owe)\b[^.?;]*[$\d]|"              # I paid $4,900 / I have a 3.4 CGPA
    r"\bwith (a|an)\s+(c?gpa\s+of\s+)?[\d.]+\s*(c?gpa)?\b")              # ... with a 3.8 GPA
# the student ASKS for their own records without saying who they are ("what is my balance?")
OWN_RECORD = re.compile(r"\bmy\s+(fees?|balance|cgpa|gpa|grades?|marks|results?|timetable|schedule|courses|classes|"
                        r"attendance|enrol\w*|credits|transcript)\b|\b(do|did|have|am)\s+i\s+(owe|paid|pay|get|got|enrol\w*|"
                        r"registered|taking|have)\b")
RULE_Q = re.compile(r"\b(can|may|must|should)\s+(i|a student|students|you)\b")

# Typo tolerance for the policy signal: "eligive", "qualifed", "refnd" must still count as policy questions.
# A missed policy signal sent "Is Aarav Sharma eligive for …" to the database only, and the answer judged
# eligibility on CGPA alone (no policy retrieved). Edit distance ≤ 1 (5–6 letters) or ≤ 2 (7+ letters).
POLICY_WORDS = ("eligible", "eligibility", "qualify", "qualifies", "qualified", "refund", "refunded", "policy",
                "policies", "penalty", "penalties", "regulation", "criteria", "requirement", "requirements",
                "withdraw", "withdrawal", "allowed", "consequences")


def _edit_distance(a: str, b: str, limit: int) -> int:
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        if min(cur) > limit:
            return limit + 1
        prev = cur
    return prev[-1]


def fuzzy_policy(q: str) -> bool:
    for tok in re.findall(r"[a-z]{5,}", q):
        limit = 2 if len(tok) >= 7 else 1
        if any(_edit_distance(tok, w, limit) <= limit for w in POLICY_WORDS):
            return True
    return False


@dataclass
class RouteDecision:
    route: str
    scores: dict
    signals: dict
    reason: str
    nearest: dict | None = None     # most similar example question per route (explains the embedding match)

    def to_dict(self) -> dict:
        return asdict(self)


class SemanticRouter:
    def __init__(self) -> None:
        self.names = list(EXEMPLARS)
        self.mats = {r: embed_queries(ex) for r, ex in EXEMPLARS.items()}

    def _sim(self, v: np.ndarray) -> tuple[dict[str, float], dict[str, str]]:
        out, nearest = {}, {}
        for r, m in self.mats.items():
            sims = m @ v
            s = np.sort(sims)[::-1]
            out[r] = float(s[:3].mean())  # top-3 mean is robust to one odd exemplar
            nearest[r] = EXEMPLARS[r][int(np.argmax(sims))]
        return out, nearest

    def route(self, question: str, ents: Entities, named_student: bool = False) -> RouteDecision:
        """named_student: a student was mentioned by NAME and resolved to an ID (see analyze())."""
        q = question.lower()
        if UNSAFE.search(question):  # guardrail: never send data-modification / injection attempts downstream
            return RouteDecision("out_of_scope", {r: 0.0 for r in self.names}, {"unsafe_request": True},
                                 "blocked by safety guard: data-modification or prompt-injection pattern")
        sims, nearest = self._sim(embed_query(question))
        has_id = bool(ents.student_ids or ents.course_codes)
        first_person = bool(FIRST_PERSON.search(q))
        self_described = first_person and bool(STATED_FACT.search(q)) and not has_id
        sig = {"entity_id": has_id, "student_named": named_student, "self_described": self_described,
               "aggregation": bool(AGG.search(q)), "record_terms": bool(RECORD.search(q)),
               "policy_terms": bool(POLICY.search(q)) or fuzzy_policy(q), "rule_question": bool(RULE_Q.search(q)), "known_entities": ents.any()}
        # asking for one's OWN record ("what is my balance?") without identifying oneself; not a rule / hypothetical
        # question about one's record ("what happens if my CGPA drops?", "can I pay my fees in instalments?")
        sig["needs_identity"] = (first_person and bool(OWN_RECORD.search(q)) and not self_described and not has_id
                                 and not sig["policy_terms"] and not re.search(r"\bif\b", q))
        # a joint (records + policy) query needs something concrete to apply the policy to: a student/course identified
        # by ID or name, or facts the student states about themselves
        anchor = has_id or self_described
        boost = {r: 0.0 for r in self.names}
        if has_id:
            boost["structured"] += 0.05
            boost["out_of_scope"] -= 0.15
        if self_described or sig["needs_identity"]:
            boost["out_of_scope"] -= 0.15
        if (sig["aggregation"] or sig["record_terms"]) and not sig["rule_question"]:
            boost["structured"] += 0.03
        if sig["policy_terms"]:
            boost["unstructured"] += 0.03
        if (anchor or sig["record_terms"]) and sig["policy_terms"]:
            boost["hybrid"] += 0.06
        if (self_described or named_student) and sig["policy_terms"]:
            boost["hybrid"] += 0.05   # exemplars use IDs; natural phrasing needs extra weight to reach the joint route
        if ents.any():
            boost["out_of_scope"] -= 0.05
        scores = {r: round(sims[r] + boost[r], 4) for r in self.names}
        ranked = sorted(scores, key=scores.get, reverse=True)
        best, second = ranked[0], ranked[1]
        margin = scores[best] - scores[second]
        reason = f"highest score {best} (margin {margin:.3f})"
        if {best, second} == {"structured", "unstructured"} and margin < 0.015 and anchor:
            best, reason = "hybrid", f"structured/unstructured too close (margin {margin:.3f}) → orchestrate both"
        if best == "hybrid" and not anchor:
            best = max(("structured", "unstructured"), key=scores.get)
            reason = f"a joint query needs a student/course (by ID or name) or stated personal facts; none found → {best}"
        if sig["needs_identity"]:
            best, reason = "structured", "asks for the user's own records, but no student ID or name was given"
        if best != "out_of_scope" and max(sims.values()) < 0.50 and not ents.any() and not self_described:
            best, reason = "out_of_scope", f"low similarity to every route ({max(sims.values()):.2f})"
        return RouteDecision(best, scores, sig, reason, nearest)


def analyze(question: str) -> tuple[Entities, RouteDecision, list[str]]:
    """Question intake: entity extraction + student-NAME resolution + routing.
    Returns (entities with resolved student IDs, route decision, ambiguous-name messages)."""
    from ..structured.value_linking import link_values   # lazy: avoids a routing <-> structured import cycle
    ents = extract(question)
    named, ambiguous = False, []
    try:
        lv = link_values(question, ents)
        for link in lv.links:
            if link.table == "students" and link.value not in ents.student_ids:
                ents.student_ids.append(link.value)
                named = True
        ambiguous = [a for a in lv.ambiguous]
    except Exception:  # noqa: BLE001 - DB unavailable: route on regex entities only
        pass
    return ents, get_router().route(question, ents, named_student=named), ambiguous


@lru_cache(maxsize=1)
def get_router() -> SemanticRouter:
    return SemanticRouter()
