"""The synthetic dataset (T6): rebuilt exactly, valid code, correct labels."""

import ast
import json
from collections import Counter
from pathlib import Path

import pytest

from pr_complexity.datasets.synthetic import (
    CLASSES,
    Block,
    Cost,
    Function,
    Generator,
    Loop,
    generate,
    load,
    pair_label,
    render,
)
from pr_complexity.synthetic_eval import evaluate_functions, evaluate_pairs

COMMITTED = Path(__file__).resolve().parent.parent / "synthetic"


def test_committed_dataset_is_rebuilt_exactly(tmp_path):
    counts = generate(tmp_path)
    assert counts == {"functions": 1000, "pairs": 500}
    for name in ("functions.jsonl", "pairs.jsonl", "handcheck.md", "handcheck.csv"):
        assert (tmp_path / name).read_bytes() == (COMMITTED / name).read_bytes(), name


def test_sizes_and_balance():
    functions = load(COMMITTED / "functions.jsonl")
    pairs = load(COMMITTED / "pairs.jsonl")
    loops = Counter(f["complexity"] for f in functions if f["family"] == "loops")
    assert loops == {c: 130 for c in CLASSES}
    shapes = Counter(f["shape"] for f in functions if f["family"] == "recursion")
    assert shapes == {"linear": 30, "divide": 30, "branching": 30}
    assert Counter(p["label"] for p in pairs) == {"regression": 200, "improvement": 100,
                                                  "no change": 200}
    assert [f["id"] for f in functions] == list(range(1000))
    assert all(f["source"].startswith(f"def {f['name']}(") for f in functions)


def test_every_source_is_valid_python():
    for f in load(COMMITTED / "functions.jsonl"):
        ast.parse(f["source"])
    for p in load(COMMITTED / "pairs.jsonl"):
        ast.parse(p["before"])
        ast.parse(p["after"])


# --- labels ------------------------------------------------------------------------


def fn(*blocks):
    return Function("f", list(blocks))


@pytest.mark.parametrize(
    "blocks, label, calls",
    [
        ([Block([], "add")], "O(1)", {}),
        ([Block([Loop("param", "x")], "add")], "O(n)", {}),
        ([Block([Loop("halve", "m")], "add")], "O(log n)", {}),
        ([Block([Loop("param", "x"), Loop("double", "m")], "add")], "O(n log n)", {}),
        ([Block([Loop("param", "x"), Loop("range", "i")], "list_in")], "O(n^3)", {}),
        ([Block([Loop("const", "i", 5)], "sorted")], "O(n log n)", {}),
        ([Block([Loop("param", "x")], "set_in")], "O(n)", {}),  # set(xs) once, O(n)
        ([Block([Loop("subsets", "mask")], "add")], "exponential", {}),
        ([Block([Loop("param", "x"), Loop("param", "y")], "db"), Block([Loop("range", "i")], "db")],
         "O(n^2)", {"db.execute": "n^2"}),
    ],
)
def test_function_labels(blocks, label, calls):
    f = fn(*blocks)
    assert (f.cost().label, f.external()) == (label, calls)


def test_costs_without_a_class():
    assert Cost(degree=2, logs=1).label is None
    assert Cost(degree=2, logs=1).name == "O(n^2 log n)"
    assert Cost(degree=1).count == "n" and Cost().count == "1"


def test_pair_labels():
    loop = [Loop("param", "x")]
    one_loop = fn(Block(loop, "add"))
    two_loops = fn(Block(loop + [Loop("param", "y")], "add"))
    assert pair_label(one_loop, two_loops) == "regression"
    assert pair_label(two_loops, one_loop) == "improvement"
    assert pair_label(one_loop, fn(Block(loop, "add"), Block([Loop("const", "i")], "add"))) \
        == "no change"
    # same class, but a database call moved into the loop: 1 -> n calls
    db_once = fn(Block(loop, "add"), Block([], "db"))
    db_in_loop = fn(Block(loop, "db"))
    assert pair_label(db_once, db_in_loop) == "regression"
    assert pair_label(db_in_loop, db_once) == "improvement"
    # a lower class with more database calls is still a regression (either is enough)
    sorted_in_loops = fn(Block(loop + [Loop("param", "y")], "sorted"))
    db_in_loops = fn(Block(loop + [Loop("param", "y")], "db"))
    assert pair_label(sorted_in_loops, db_in_loops) == "regression"


def test_render():
    source = render(Function("f", [Block([Loop("count", "m"), Loop("param", "x")], "db",
                                         helper=True)], acc="hits", guard=True))
    assert source == (
        "def f(xs: list[int], n: int, db):\n"
        "    if not xs:\n"
        "        return 0\n"
        "    hits = 0\n"
        "    m = 0\n"
        "    while m < n:\n"
        "        for x in xs:\n"
        "            tmp = x * 2 + 1\n"
        '            db.execute("UPDATE stats SET hits = hits + 1 WHERE id = ?", (tmp,))\n'
        "        m += 1\n"
        "    return hits\n")


def test_improvements_are_regressions_run_backwards():
    pairs = load(COMMITTED / "pairs.jsonl")
    changes = Counter((p["label"], p["mutation"]) for p in pairs)
    assert {m for (label, m) in changes if label == "improvement"} == {
        "remove_nesting", "param_to_const", "count_to_halve", "list_to_set",
        "sorted_out_of_loop", "db_out_of_loop"}


# --- scoring -----------------------------------------------------------------------


def test_scores_on_a_small_dataset():
    gen = Generator(seed=7)
    functions = gen.functions(per_class=2, recursive_each=1)
    pairs = gen.pairs({"regression": 4, "improvement": 2, "no change": 4})
    scored = evaluate_functions(functions)
    assert scored["summary"]["loops"] == {"functions": 14, "coverage": 100.0, "accuracy": 100.0}
    assert scored["summary"]["recursion"]["coverage"] == 0.0  # D2: recursion is unknown
    result = evaluate_pairs(pairs)
    assert (result["detection rate"], result["false alarm rate"]) == (100.0, 0.0)
    json.dumps(scored)  # results can be saved as JSON
