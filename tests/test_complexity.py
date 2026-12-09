"""Complexity class of a function (T3.3): combining loop bounds."""

import pytest

from pr_complexity.analysis import Cost, analyse, estimate_complexity
from pr_complexity.graphs import build_graph


def complexity(body, params="xs, n"):
    lines = "".join(f"    {line}\n" for line in body.split("\n"))
    return estimate_complexity(build_graph(f"def f({params}):\n{lines}"))


# --- labelled examples (Table 1 of the scope) ------------------------------------

NOT_YET = {
    "merge_sort": "recursion is reported as unknown (D2)",
}


def test_expected_complexity(single_example):
    name, source, expected = single_example
    if name in NOT_YET:
        pytest.xfail(NOT_YET[name])
    assert estimate_complexity(build_graph(source)) == expected, name


# --- combining loops ---------------------------------------------------------------


@pytest.mark.parametrize(
    "body, expected",
    [
        ("return n", "O(1)"),
        ("for x in xs:\n    print(x)", "O(n)"),
        ("for a in xs:\n    for b in xs:\n        print(a, b)", "O(n^2)"),
        ("for a in xs:\n    for b in xs:\n        for c in xs:\n            print(a, b, c)",
         "O(n^3)"),
        ("for x in xs:\n    print(x)\nfor a in xs:\n    for b in xs:\n        print(a, b)",
         "O(n^2)"),
        ("for x in xs:\n    m = n\n    while m > 1:\n        m //= 2", "O(n log n)"),
        ("for i in range(10):\n    for x in xs:\n        print(x)", "O(n)"),
        ("for x in xs:\n    print(sum(y for y in xs))", "O(n^2)"),
        ("return [[a * b for b in xs] for a in xs]", "O(n^2)"),
        ("for mask in range(1 << n):\n    print(mask)", "exponential"),
        ("while n > 1:\n    n //= 2\nfor x in xs:\n    print(x)", "O(n)"),
    ],
)
def test_combining(body, expected):
    assert complexity(body) == expected


def test_four_nested_loops_have_no_class():
    body = ("for a in xs:\n    for b in xs:\n        for c in xs:\n"
            "            for d in xs:\n                print(a, b, c, d)")
    assert complexity(body) == "unknown"


def test_one_unknown_loop_makes_the_function_unknown():
    estimate = analyse(build_graph(
        "def f(xs, q):\n    for x in xs:\n        print(x)\n"
        "    while q:\n        q.append(q.pop())\n"
    ))
    assert estimate.complexity == "unknown"
    assert estimate.reason.startswith("line 4:")


def test_explanation_follows_the_most_expensive_nesting():
    estimate = analyse(build_graph(
        "def f(xs):\n    for a in xs:\n        print(a)\n"
        "    for b in xs:\n        for c in xs:\n            print(b, c)\n"
    ))
    assert estimate.reason == "for at line 4 (O(n)) > for at line 5 (O(n))"


def test_cost_order_and_classes():
    assert Cost(degree=1) < Cost(degree=1, logs=1) < Cost(degree=2) < Cost(exponential=True)
    assert Cost(logs=2).complexity() == "O(log n)"
    assert Cost(degree=2, logs=1).complexity() == "O(n^2)"


# --- recursion (D2) ----------------------------------------------------------------


def test_recursive_function_is_unknown():
    estimate = analyse(build_graph(
        "def fact(n):\n    if n < 2:\n        return 1\n    return n * fact(n - 1)\n"
    ))
    assert estimate.complexity == "unknown"
    assert "recursive call at line 4" in estimate.reason


def test_recursive_method_is_unknown():
    source = "def walk(self, node):\n    for c in node.children:\n        self.walk(c)\n"
    assert estimate_complexity(build_graph(source)) == "unknown"


def test_call_to_a_nested_helper_with_the_same_name_is_not_recursion():
    source = (
        "def f(xs):\n"
        "    def g(ys):\n"
        "        return g(ys[1:]) if ys else 0\n"
        "    return len(xs)\n"
    )
    assert estimate_complexity(build_graph(source)) == "O(1)"


# --- retry loops (agreed with supervisor, 25/11) -----------------------------------


def test_retry_loop_is_skipped():
    source = (
        "def fetch(url):\n"
        "    while True:\n"
        "        try:\n"
        "            r = get(url)\n"
        "            break\n"
        "        except IOError:\n"
        "            continue\n"
        "    return r\n"
    )
    estimate = analyse(build_graph(source))
    assert (estimate.complexity, estimate.skipped) == ("O(1)", [2])


def test_retry_loop_inside_a_loop_counts_once_per_item():
    source = (
        "def fetch_all(urls):\n"
        "    for u in urls:\n"
        "        while True:\n"
        "            try:\n"
        "                get(u)\n"
        "                break\n"
        "            except IOError:\n"
        "                pass\n"
    )
    assert estimate_complexity(build_graph(source)) == "O(n)"


def test_while_true_without_try_is_not_a_retry_loop():
    source = "def f(n):\n    while True:\n        n -= 1\n        if n < 0:\n            break\n"
    assert estimate_complexity(build_graph(source)) == "unknown"


def test_recursion_found_when_the_body_starts_with_a_comment():
    # a comment at the name's column once made the name ambiguous (CodeComplex 4530)
    source = ("def go(k):\n    # a comment\n    if k:\n        go(k - 1)\n")
    assert analyse(build_graph(source)).reason == "recursive call at line 4, not estimated (D2)"
