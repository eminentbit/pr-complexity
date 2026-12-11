"""External calls found in CodeComplex, as a check for false matches (T4).

    cd experiments/external_calls && python codecomplex_matches.py > results.json

CodeComplex programs are competitive-programming solutions: they read input
and print output, and never use a database, a network or a subprocess. So
any call of those kinds found here is a false match, most likely from a
method pattern matched by name (``execute``, ``recv``). All 4,900 programs
are scanned (no labels are used, so the test split is not looked at).
"""

import json
from collections import Counter

from pr_complexity.datasets.codecomplex import DEFAULT_PATH, load_codecomplex
from pr_complexity.program import analyse_program


def main() -> None:
    programs = load_codecomplex(DEFAULT_PATH)
    calls: Counter = Counter()
    with_calls: Counter = Counter()
    examples: dict[str, int] = {}
    for program in programs:
        result = analyse_program(program.src)
        found = set()
        for estimate in [result.top_level, *result.functions.values()]:
            for call in estimate.external if estimate else []:
                key = f"{call.category}: {call.label.split('(')[0]}"
                calls[key] += 1
                found.add(call.category)
                examples.setdefault(key, program.id)
        for category in found:
            with_calls[category] += 1
    print(json.dumps({
        "programs": len(programs),
        "programs with a call, by category": dict(with_calls.most_common()),
        "calls by pattern": dict(calls.most_common()),
        "an example program id per pattern": examples,
    }, indent=2))


if __name__ == "__main__":
    main()
