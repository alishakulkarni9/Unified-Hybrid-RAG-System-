"""Text-to-SQL evaluation: execution accuracy against independently written ground-truth SQL.

    python -m eval.run_sql_eval --provider groq [--runs 2] [--only Q01,Q07] [--sleep 12]

A prediction is correct when, for every 'required' group of ground-truth columns, the predicted
result has a column with the same values (rounded to 2 dp) and the rows align (see sql_golden.json).
Extra predicted columns (names, the measure used in a filter) are allowed. Results are written to
eval/results/sql_eval_<provider>.json. Requires a real LLM (the mock provider writes no SQL)."""
from __future__ import annotations

import argparse
import json
import statistics
import time
from collections import Counter, defaultdict
from pathlib import Path

from app.db import run_readonly
from app.llm.provider import get_llm
from app.routing.entities import extract
from app.structured.text_to_sql import text_to_sql

HERE = Path(__file__).parent


def _v(x):
    if isinstance(x, bool):
        return x
    if isinstance(x, (int, float)):
        return round(float(x), 2)
    return str(x).strip() if x is not None else None


def _key(x):
    return (str(type(x)), str(x))


def score(pred_cols, pred_rows, gold_cols, gold_rows, required, mode, distinct=False) -> tuple[bool, str]:
    """distinct=True (entity-list questions such as 'which students ...'): compare the SET of entities, so a
    prediction that adds per-row detail (one row per student x course) is not penalised for repeating keys."""
    if mode == "empty":
        return (len(pred_rows) == 0, f"expected no rows, got {len(pred_rows)}")
    if mode == "top":
        pred_rows = pred_rows[:len(gold_rows)]
    if not distinct and len(pred_rows) != len(gold_rows):
        return False, f"row count {len(pred_rows)} != {len(gold_rows)}"
    norm = (lambda vals: sorted(set(vals), key=_key)) if distinct else (lambda vals: sorted(vals, key=_key))
    pcols = [[_v(r[i]) for r in pred_rows] for i in range(len(pred_cols))]
    mapping = []
    for group in required:
        found = None
        for gname in group:
            gi = gold_cols.index(gname)
            gvals = norm(_v(r[gi]) for r in gold_rows)
            for pi, pv in enumerate(pcols):
                if norm(pv) == gvals:
                    found = (gi, pi)
                    break
            if found:
                break
        if not found:
            return False, f"no predicted column matches {group}"
        mapping.append(found)
    gold_t = Counter(tuple(_v(r[g]) for g, _ in mapping) for r in gold_rows)
    pred_t = Counter(tuple(pcols[p][k] for _, p in mapping) for k in range(len(pred_rows)))
    if distinct:
        gold_t, pred_t = set(gold_t), set(pred_t)
    return (gold_t == pred_t, "ok" if gold_t == pred_t else "columns match individually but rows do not align")


def evaluate(items, generate, runs: int, sleep: float) -> dict:
    per = []
    for run in range(1, runs + 1):
        for it in items:
            t0 = time.perf_counter()
            out = generate(it["q"])
            ms = (time.perf_counter() - t0) * 1000
            rec = {"run": run, "id": it["id"], "category": it["category"], **out, "db_ms": out.get("ms"), "ms": round(ms)}
            if it["mode"] == "cannot_answer":
                rec["correct"], rec["detail"] = bool(out.get("unanswerable")), out.get("reason", "")
            elif not out.get("ok"):
                rec["correct"], rec["detail"] = False, out.get("reason", "no SQL")
            else:
                g = run_readonly(it["gold"])
                rec["correct"], rec["detail"] = score(out["columns"], out["rows"], g["columns"], g["rows"],
                                                      it["required"], it["mode"], it.get("distinct", False))
            rec["rows"] = (out.get("rows") or [])[:200]   # kept so results can be re-scored without new LLM calls
            per.append(rec)
            print(f"run{run} {it['id']} {'PASS' if rec['correct'] else 'FAIL'} {rec['ms']}ms "
                  f"attempts={len(out.get('attempts', []))} {'' if rec['correct'] else rec['detail'][:120]}", flush=True)
            time.sleep(sleep)
    by_cat = defaultdict(list)
    for r in per:
        by_cat[r["category"]].append(r["correct"])
    answered = [r for r in per if r.get("ok")]
    runs_ok = defaultdict(list)
    for r in per:
        runs_ok[r["run"]].append(r["correct"])
    return {
        "n_questions": len(items), "runs": runs,
        "execution_accuracy": round(sum(r["correct"] for r in per) / len(per), 3),
        "execution_accuracy_per_run": {k: round(sum(v) / len(v), 3) for k, v in runs_ok.items()},
        "consistent_across_runs": _consistency(per) if runs > 1 else None,
        "valid_sql_rate": round(len(answered) / len(per), 3),
        "first_attempt_ok_rate": round(sum(1 for r in answered if len(r.get("attempts", [])) == 1) / max(1, len(answered)), 3),
        "mean_llm_attempts": round(statistics.mean(len(r.get("attempts", [])) or 1 for r in per), 2),
        "repair_outcomes": dict(Counter(a.get("outcome") for r in per for a in r.get("attempts", [])
                                        if a.get("outcome") != "ok")),
        "median_ms": round(statistics.median(r["ms"] for r in per)),
        "by_category": {k: f"{sum(v)}/{len(v)}" for k, v in sorted(by_cat.items())},
        "failures": [{"run": r["run"], "id": r["id"], "detail": r["detail"], "sql": r.get("sql", "")} for r in per if not r["correct"]],
        "per_item": per,
    }


def _consistency(per) -> float:
    by = defaultdict(list)
    for r in per:
        by[r["id"]].append(r["correct"])
    return round(sum(1 for v in by.values() if len(set(v)) == 1) / len(by), 3)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--provider", default="groq")
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--only", default="")
    ap.add_argument("--sleep", type=float, default=12.0, help="pause between questions (provider token-per-minute limit)")
    ap.add_argument("--label", default="")
    a = ap.parse_args()
    llm = get_llm(a.provider)
    if not llm.available:
        raise SystemExit("Text-to-SQL evaluation needs a real LLM provider (mock writes no SQL).")
    items = json.loads((HERE / "sql_golden.json").read_text(encoding="utf-8"))["items"]
    if a.only:
        items = [i for i in items if i["id"] in a.only.split(",")]

    def generate(q):
        # A provider throttle (tokens-per-minute) is an infrastructure error, not a model error: wait and retry.
        for wait in (30, 60, 90, None):
            out = text_to_sql(q, extract(q), llm, []).to_dict()
            if not (out.get("llm_error") and "RateLimit" in out.get("reason", "")) or wait is None:
                return out
            generate.throttled += 1
            time.sleep(wait)

    generate.throttled = 0

    res = evaluate(items, generate, a.runs, a.sleep)
    res["llm"] = llm.name
    res["rate_limit_retries"] = generate.throttled
    out = HERE / "results" / f"sql_eval_{a.label or a.provider}.json"
    out.write_text(json.dumps(res, indent=2, default=str), encoding="utf-8")
    print(json.dumps({k: v for k, v in res.items() if k not in ("per_item",)}, indent=2, default=str)[:4000])
    print("->", out)


if __name__ == "__main__":
    main()
