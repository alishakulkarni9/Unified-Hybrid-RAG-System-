"""Evaluation harness:  python -m eval.run_eval [--provider mock|groq] [--no-answers]
Metrics:
  * Routing accuracy + confusion matrix (all questions)
  * Retrieval Recall@5 / MRR for dense vs keyword vs hybrid(RRF) — ablation (questions with a gold doc)
  * Structured exactness: pipeline SQL value == ground-truth SQL (questions with truth_sql)
  * Answer containment (expected fact present in answer/evidence) and abstention accuracy
Writes eval/results/latest.json and a markdown summary."""
from __future__ import annotations

import argparse
import json
import statistics
import time
from collections import Counter, defaultdict
from pathlib import Path

from app.db import run_readonly
from app.pipeline.graph import run
from app.retrieval.hybrid import hybrid_search
from app.routing.entities import extract
from app.routing.router import get_router

HERE = Path(__file__).parent
ROUTES = ["structured", "unstructured", "hybrid", "out_of_scope"]


def retrieval_metrics(items: list[dict]) -> dict:
    out = {}
    for mode in ("dense", "keyword", "hybrid"):
        rec, rr = [], []
        for it in items:
            hits, _ = hybrid_search(it["q"], k=5, mode=mode)
            docs = [h.doc_id for h in hits]
            rank = next((i for i, d in enumerate(docs, 1) if d == it["doc"]), None)
            rec.append(1.0 if rank else 0.0)
            rr.append(1.0 / rank if rank else 0.0)
        out[mode] = {"recall@5": round(statistics.mean(rec), 3), "mrr": round(statistics.mean(rr), 3)}
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--provider", default="mock")
    ap.add_argument("--no-answers", action="store_true", help="only routing + retrieval metrics")
    ap.add_argument("--only", default="", help="comma-separated id prefixes, e.g. H or S,U (limits LLM usage)")
    args = ap.parse_args()
    gold = json.loads((HERE / "golden_set.json").read_text(encoding="utf-8"))
    if args.only:
        gold = [it for it in gold if it["id"].startswith(tuple(args.only.split(",")))]
    router = get_router()

    # 1) routing
    confusion: dict[str, Counter] = defaultdict(Counter)
    lat = []
    for it in gold:
        t0 = time.perf_counter()
        got = router.route(it["q"], extract(it["q"])).route
        lat.append((time.perf_counter() - t0) * 1000)
        it["routed"] = got
        confusion[it["route"]][got] += 1
    ok_route = lambda it: it["routed"] in (it["route"], it.get("alt_route"))  # noqa: E731
    routing_acc = sum(ok_route(it) for it in gold) / len(gold)

    # 2) retrieval ablation (unstructured + hybrid items with a gold document)
    retr = retrieval_metrics([it for it in gold if it.get("doc") and it["route"] == "unstructured"])

    results = {"n": len(gold), "routing": {"accuracy": round(routing_acc, 3),
               "median_ms": round(statistics.median(lat), 1),
               "confusion": {k: dict(v) for k, v in confusion.items()},
               "misroutes": [(it["id"], it["route"], it["routed"]) for it in gold if not ok_route(it)]},
               "retrieval": retr, "provider": args.provider}

    # 3) end-to-end answers
    if not args.no_answers:
        exact, contain, abst, e2e_lat, grounded, rows, verdicts = [], [], [], [], [], [], []
        for it in gold:
            r = run(it["q"], provider=args.provider)
            e2e_lat.append(r["total_ms"])
            grounded.append(r["grounded"])
            blob = r["answer"] + " " + " ".join(str(s.get("content", "")) + " " + json.dumps(s.get("rows", ""))
                                               for s in r["sources"])
            rec = {"id": it["id"], "route": r["route"], "abstained": r["abstained"], "retries": r["retries"],
                   "grounded": r["grounded"], "ms": r["total_ms"]}
            if it.get("truth_sql"):
                truth = run_readonly(it["truth_sql"])["rows"][0][0]
                vals = [v for s in r["sources"] if s["type"] == "sql" for row in s["rows"] for v in row]
                ok = any(isinstance(v, (int, float)) and abs(float(v) - float(truth)) < 0.01 for v in vals)
                exact.append(ok)
                rec["exact"] = ok
            if it.get("expect") and not (it.get("llm_only") and args.provider == "mock"):  # calculations need an LLM
                ok = it["expect"].lower() in blob.lower()
                contain.append(ok)
                rec["contains_expected"] = ok
            if it.get("verdict") and args.provider != "mock":  # offline mode quotes evidence, it does not judge  # yes/no eligibility verdict read from the answer's first line
                head = r["answer"].split("\n")[0].lower()
                said_no = any(w in head for w in ("not eligible", "does not", "not currently", "ineligible", "cannot", "not qualify", "no,"))
                ok = (said_no and it["verdict"] == "no") or (not said_no and it["verdict"] == "yes" and not r["abstained"])
                verdicts.append(ok)
                rec["verdict_ok"] = ok
            if it["route"] == "out_of_scope" or r["abstained"]:
                abst.append(r["abstained"] == (it["route"] == "out_of_scope"))
            rows.append(rec)
        results["answers"] = {
            "structured_exact_match": round(sum(exact) / len(exact), 3) if exact else None,  # None = not measured
            "expected_fact_found": round(sum(contain) / len(contain), 3) if contain else None,
            "abstention_accuracy": round(sum(abst) / len(abst), 3) if abst else None,
            "grounded_rate": round(sum(grounded) / len(grounded), 3),
            "eligibility_verdict_accuracy": (round(sum(verdicts) / len(verdicts), 3) if verdicts else None),
            "median_latency_ms": round(statistics.median(e2e_lat), 1), "per_question": rows}

    out_dir = HERE / "results"
    out_dir.mkdir(exist_ok=True)
    (out_dir / f"latest_{args.provider}{'_' + args.only.replace(',', '') if args.only else ''}.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in results.items() if k != "answers"}, indent=2))
    if "answers" in results:
        print(json.dumps({k: v for k, v in results["answers"].items() if k != "per_question"}, indent=2))


if __name__ == "__main__":
    main()
