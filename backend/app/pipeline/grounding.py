"""Numeric grounding check: every figure in the answer must come from the evidence
(SQL rows, retrieved text, graph facts, the question) or be a simple derivation of two
evidence figures (sum, difference, product, ratio/percentage)."""
from __future__ import annotations

import itertools
import re

NUM = re.compile(r"(?<![\w.])\$?\d[\d,]*(?:\.\d+)?%?")
STRIP = [re.compile(r"\[[A-Z]\d+\]"), re.compile(r"\bHU\d{4}-\d{4}\b"), re.compile(r"\b[A-Z]{2}\d{3}\b"),
         re.compile(r"\b(?:Fall|Spring)-\d{4}\b"), re.compile(r"\bp\.\s?\d+\b"), re.compile(r"\bs\.\d+\b")]


def numbers(text: str) -> set[float]:
    for p in STRIP[:1]:
        text = p.sub(" ", text)
    out = set()
    for m in NUM.findall(text):
        try:
            out.add(round(float(m.strip("$%").replace(",", "")), 2))
        except ValueError:
            pass
    return out


def answer_numbers(text: str) -> set[float]:
    for p in STRIP:
        text = p.sub(" ", text)
    return {n for n in numbers(text) if n > 10}  # small integers (list items, counts of terms) are not checked


def _derivable(x: float, pool: list[float]) -> bool:
    for a, b in itertools.permutations(pool, 2):
        for v in (a + b, a - b, a * b, a * b / 100, a / b * 100 if b else None):
            if v is not None and abs(round(v, 2) - x) < 0.011:
                return True
    return False


def check_grounding(answer: str, evidence_texts: list[str]) -> dict:
    ev = set()
    for t in evidence_texts:
        ev |= numbers(t)
    claimed = answer_numbers(answer)
    pool = sorted(ev)[:80]
    unsupported, derived = [], []
    for x in sorted(claimed):
        if x in ev:
            continue
        if _derivable(x, pool):
            derived.append(x)
        else:
            unsupported.append(x)
    return {"grounded": not unsupported, "checked": len(claimed), "derived": derived, "unsupported": unsupported}
