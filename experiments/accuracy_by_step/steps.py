"""Dev-split accuracy as each part of the analysis is added.

    python experiments/accuracy_by_step/steps.py > experiments/accuracy_by_step/results.json

Each step adds one part to the one before, so the gain of each part can be
read off. The last rows vary the cost table of built-in calls on the full
analysis. Dev split only; the test split stays unused.
"""

import json
from collections import Counter
from contextlib import contextmanager
from unittest import mock

from pr_complexity import bounds
from pr_complexity.analysis import analyse
from pr_complexity.bounds import input_functions
from pr_complexity.datasets.codecomplex import DEFAULT_PATH, load_codecomplex, select
from pr_complexity.graphs import GraphBuildError, build_graph, wrap_module
from pr_complexity.program import analyse_program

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


def top_level_only(source, builtin_costs=True):
    """The analysis before calls to own functions: top-level code alone."""
    try:
        graph = build_graph(wrap_module(source))
    except GraphBuildError:
        return "unknown"
    return analyse(graph, input_functions(source), builtin_costs).complexity


def whole_program(source):
    top = analyse_program(source).top_level
    return "unknown" if top is None else top.complexity


def evaluate(programs, predict):
    counts = Counter()
    for program in programs:
        predicted = predict(program.src)
        for group in ("all", "with functions" if program.has_functions else "no functions",
                      f"label {program.label}"):
            counts[group, "programs"] += 1
            counts[group, "answered"] += predicted != "unknown"
            counts[group, "correct"] += predicted == program.label
    out = {}
    for group in sorted({g for g, _ in counts}):
        n, answered = counts[group, "programs"], counts[group, "answered"]
        out[group] = {
            "accuracy": round(100 * counts[group, "correct"] / n, 1),
            "coverage": round(100 * answered / n, 1),
            "when answered": round(100 * counts[group, "correct"] / answered, 1)
            if answered else None,
        }
    return out


def main() -> None:
    programs = select(load_codecomplex(DEFAULT_PATH), "dev")
    no_input_rule = mock.patch.object(bounds, "_reads_input", lambda *a: False)
    results = {}
    results["1 loops only (T3.3)"] = evaluate(
        programs, lambda s: top_level_only(s, builtin_costs=False))
    with no_input_rule:
        results["2 + built-in calls (T3.4)"] = evaluate(programs, top_level_only)
    results["3 + reading input not costed"] = evaluate(programs, top_level_only)
    results["4 + own functions, globals, return values"] = evaluate(programs, whole_program)
    with without("CONVERSION_CALLS"):
        results["4, without conversions"] = evaluate(programs, whole_program)
    with without(*TABLES):
        results["4, sorting only"] = evaluate(programs, whole_program)
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
