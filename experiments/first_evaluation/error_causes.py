"""Sort the wrong answers of a dev-split evaluation by likely cause.

Run the evaluation first, saving its predictions:

    pr-complexity codecomplex-eval --split dev --predictions dev_predictions.csv
    python experiments/first_evaluation/error_causes.py dev_predictions.csv

"Too low" answers are split into the two missing features that explain them:
calls to the program's own functions are not costed yet, and neither are
built-in calls such as sorted() (T3.4). The split is a rough guide, made by
looking at the source text, not a proof of the cause.
"""

import argparse
import csv
import json
import re
from collections import Counter

from pr_complexity.datasets.codecomplex import DEFAULT_PATH, load_codecomplex

ORDER = ["O(1)", "O(log n)", "O(n)", "O(n log n)", "O(n^2)", "O(n^3)", "exponential"]
SORTS = re.compile(r"\bsorted\s*\(|\.sort\s*\(")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("predictions", help="CSV written by codecomplex-eval --predictions")
    args = parser.parse_args()

    programs = {p.id: p for p in load_codecomplex(DEFAULT_PATH)}
    causes: Counter = Counter()
    pairs: Counter = Counter()
    with open(args.predictions, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            label, predicted = row["label"], row["predicted"]
            if predicted in ("unknown", label):
                continue
            too_low = ORDER.index(predicted) < ORDER.index(label)
            source = programs[int(row["id"])].src
            if not too_low:
                cause = "too high"
                pairs[f"{label} -> {predicted}"] += 1
            elif row["group"] == "with functions":
                cause = "too low, program has functions (own calls not costed)"
            elif label == "O(n log n)" and SORTS.search(source):
                cause = "too low, O(n log n) program that sorts (T3.4)"
            else:
                cause = "too low, other"
            causes[cause] += 1

    print(json.dumps({
        "wrong answers": sum(causes.values()),
        "by cause": dict(causes.most_common()),
        "too high, by label -> predicted": dict(pairs.most_common(8)),
    }, indent=2))


if __name__ == "__main__":
    main()
