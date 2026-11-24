"""Routing accuracy on natural, ID-free student questions (no LLM; embeddings + rules only).
    python -m eval.run_routing_natural"""
from __future__ import annotations

import json
from pathlib import Path

from app.routing.router import analyze

HERE = Path(__file__).parent


def main() -> None:
    items = json.loads((HERE / "routing_natural.json").read_text(encoding="utf-8"))["items"]
    ok = ident_ok = ident_n = 0
    for it in items:
        ents, d, _ = analyze(it["q"])
        good = d.route in (it["route"], it.get("alt"))
        ok += good
        if it.get("needs_identity"):
            ident_n += 1
            ident_ok += bool(d.signals.get("needs_identity"))
        print(f"{'ok  ' if good else 'MISS'} {it['id']} expected {it['route']:12} got {d.route:12} "
              f"named={d.signals.get('student_named')} self={d.signals.get('self_described')} | {it['q'][:70]}")
    print(f"\nnatural routing accuracy: {ok}/{len(items)} = {ok / len(items):.3f}; "
          f"'ask for student ID' detected: {ident_ok}/{ident_n}")


if __name__ == "__main__":
    main()
