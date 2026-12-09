"""Dev-split accuracy with different cost tables for built-in calls (T3.4).

    python experiments/builtin_costs/compare_tables.py > experiments/builtin_costs/results.json

Each variant runs the same analysis with part of the cost table removed, so
the effect of each group of calls can be seen. Dev split only.
"""

import json
from collections import Counter
from contextlib import contextmanager

from pr_complexity import bounds
from pr_complexity.analysis import analyse
from pr_complexity.bounds import input_functions
from pr_complexity.datasets.codecomplex import DEFAULT_PATH, load_codecomplex, select
from pr_complexity.graphs import GraphBuildError, build_graph, wrap_module

TABLES = ("CONVERSION_CALLS", "LINEAR_CALLS", "LINEAR_METHODS", "LINEAR_ARGUMENT_METHODS")


@contextmanager
def without(*tables):
    saved = {t: set(getattr(bounds, t)) for t in tables}
    for t in tables:
        getattr(bounds, t).clear()
    try:
        yield
    finally:
        for t, names in saved.items():
            getattr(bounds, t).update(names)


def evaluate(programs, builtin_costs=True):
    counts = Counter()
    for program, graph, helpers in programs:
        predicted = ("unknown" if graph is None
                     else analyse(graph, helpers, builtin_costs).complexity)
        for group in ("all", "with functions" if program.has_functions else "no functions",
                      f"label {program.label}"):
            counts[group, "programs"] += 1
            counts[group, "answered"] += predicted != "unknown"
            counts[group, "correct"] += predicted == program.label
    return {
        group: {"accuracy": round(100 * counts[group, "correct"] / counts[group, "programs"], 1),
                "coverage": round(100 * counts[group, "answered"] / counts[group, "programs"], 1)}
        for group in sorted({g for g, _ in counts})
    }


def main() -> None:
    programs = []
    for p in select(load_codecomplex(DEFAULT_PATH), "dev"):
        try:
            programs.append((p, build_graph(wrap_module(p.src)), input_functions(p.src)))
        except GraphBuildError:
            programs.append((p, None, None))

    results = {"no call costs (T3.3)": evaluate(programs, builtin_costs=False),
               "full table (default)": evaluate(programs)}
    with without("CONVERSION_CALLS"):
        results["without conversions"] = evaluate(programs)
    with without(*TABLES):
        results["sorting only"] = evaluate(programs)
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
