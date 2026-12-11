"""How many loops get a known bound, by kind, and why the rest do not.

    python experiments/accuracy_by_step/loop_coverage.py

Every loop of every function (and of the top-level code) in the dev split,
with the whole-file analysis. Unknown loops are grouped by the shape of
their reason, with an example program id and line.
"""

import re
from collections import Counter

from pr_complexity.datasets.codecomplex import DEFAULT_PATH, load_codecomplex, select
from pr_complexity.program import analyse_program


def shape(reason: str) -> str:
    """The reason with the code it quotes and its numbers left out."""
    return re.sub(r"\d+", "N", re.sub(r"`[^`]*`", "`…`", reason))[:75]


def main() -> None:
    total, known, unknown = Counter(), Counter(), Counter()
    example: dict[tuple[str, str], tuple[int, int]] = {}
    for program in select(load_codecomplex(DEFAULT_PATH), "dev"):
        result = analyse_program(program.src)
        for estimate in [result.top_level, *result.functions.values()]:
            if estimate is None:
                continue
            for loop in estimate.loops:
                bound = estimate.bounds.get(loop.header)
                total[loop.kind] += 1
                if bound is not None and bound.kind != "unknown":
                    known[loop.kind] += 1
                    continue
                key = (loop.kind, shape(bound.reason) if bound else "not bounded")
                unknown[key] += 1
                example.setdefault(key, (program.id, loop.line))

    for kind in ("for", "comprehension", "while"):
        print(f"{kind:14} {known[kind]:5} of {total[kind]:5} "
              f"({100 * known[kind] / total[kind]:.1f}%)")
    all_known, all_total = sum(known.values()), sum(total.values())
    print(f"{'all':14} {all_known:5} of {all_total:5} ({100 * all_known / all_total:.1f}%)")
    print("\nunknown loops by reason (example program:line):")
    for (kind, reason), count in unknown.most_common(25):
        program_id, line = example[kind, reason]
        print(f"{count:5} {kind:13} {reason:75} {program_id}:{line}")


if __name__ == "__main__":
    main()
