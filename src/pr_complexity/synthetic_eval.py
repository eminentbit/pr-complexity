"""Scores on the synthetic dataset (T6; the measures of scope section 7.1).

Single functions (RQ1): accuracy and coverage per class, a confusion
matrix, and whether each database call's count is right. Recursive
functions are scored separately: by decision D2 the analysis reports them
as unknown, so they show how much of the dataset that decision costs.

Pairs (RQ3): the detection rate (regressions flagged / regressions), the
false-alarm rate (no-change pairs flagged / no-change pairs), precision
(regressions among flagged pairs), and how many improvements were flagged.

The functions are built only from constructs the analysis supports, so high
scores here show the rules are implemented correctly on those constructs;
how far they carry to real code is what CodeComplex measures.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from .analysis import COMPLEXITY_CLASSES
from .compare import compare_sources
from .datasets.synthetic import load
from .external import count_text, summarise
from .program import analyse_program


def evaluate_functions(records: list[dict]) -> dict:
    by_class: dict[str, Counter] = {}
    confusion: Counter = Counter()
    external = Counter()
    rows = []
    for record in records:
        estimate = analyse_program(record["source"]).functions[record["name"]]
        truth, predicted = record["complexity"], estimate.complexity
        group = "recursion" if record["family"] == "recursion" else "loops"
        stats = by_class.setdefault(f"{group}: {truth}", Counter())
        stats["functions"] += 1
        stats["answered"] += predicted != "unknown"
        stats["correct"] += predicted == truth
        confusion[truth, predicted] += 1
        counts = {k.split("(")[0].replace(" via ", ""): count_text(v)
                  for k, v in summarise(estimate.external).items()}
        for call, expected in record["external_calls"].items():
            external["calls"] += 1
            external["correct"] += counts.get(call) == expected
        rows.append({"id": record["id"], "family": record["family"], "truth": truth,
                     "predicted": predicted, "reason": estimate.reason})

    def score(stats: Counter) -> dict:
        n = stats["functions"]
        return {"functions": n,
                "coverage": round(100 * stats["answered"] / n, 1),
                "accuracy": round(100 * stats["correct"] / n, 1)}

    totals = {g: sum((s for k, s in by_class.items() if k.startswith(g)), Counter())
              for g in ("loops", "recursion")}
    totals["all"] = totals["loops"] + totals["recursion"]
    return {
        "summary": {g: score(s) for g, s in totals.items() if s["functions"]},
        "by class": {k: score(s) for k, s in sorted(by_class.items())},
        "external call counts": {
            "calls": external["calls"],
            "correct": external["correct"],
            "accuracy": round(100 * external["correct"] / external["calls"], 1)
            if external["calls"] else None},
        "confusion": [{"truth": t, "predicted": p, "functions": n}
                      for (t, p), n in sorted(confusion.items(), key=_class_order)],
        "rows": rows,
    }


def evaluate_pairs(records: list[dict]) -> dict:
    flagged = Counter()
    labels = Counter()
    by_change = {}
    rows = []
    for record in records:
        result = compare_sources(record["before"], record["after"], f"{record['name']}.py")
        hit = bool(result.regressions)
        labels[record["label"]] += 1
        flagged[record["label"]] += hit
        change = by_change.setdefault(f"{record['label']}: {record['mutation']}", Counter())
        change["pairs"] += 1
        change["flagged"] += hit
        rows.append({"id": record["id"], "label": record["label"],
                     "mutation": record["mutation"], "flagged": hit,
                     "verdicts": [f"{c.name}: {c.verdict}" for c in result.changes]})
    total_flagged = sum(flagged.values())
    return {
        "pairs": dict(labels),
        "detection rate": _pct(flagged["regression"], labels["regression"]),
        "false alarm rate": _pct(flagged["no change"], labels["no change"]),
        "improvements flagged": _pct(flagged["improvement"], labels["improvement"]),
        "precision": _pct(flagged["regression"], total_flagged),
        "by change": {k: {"pairs": c["pairs"], "flagged": c["flagged"]}
                      for k, c in sorted(by_change.items())},
        "rows": rows,
    }


def evaluate(folder: str | Path) -> dict:
    folder = Path(folder)
    return {"functions": evaluate_functions(load(folder / "functions.jsonl")),
            "pairs": evaluate_pairs(load(folder / "pairs.jsonl"))}


def _pct(part: int, whole: int) -> float | None:
    return round(100 * part / whole, 1) if whole else None


def _class_order(item) -> tuple:
    (truth, predicted), _ = item
    order = {c: i for i, c in enumerate(COMPLEXITY_CLASSES)}
    return (order.get(truth, 99), order.get(predicted, 99))
