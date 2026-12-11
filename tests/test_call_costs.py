"""Costs of built-in calls (T3.4)."""

import pytest

from pr_complexity.analysis import analyse, estimate_complexity
from pr_complexity.bounds import call_costs
from pr_complexity.graphs import build_graph
from pr_complexity.loops import find_loops


def calls(body, params="xs, n"):
    lines = "".join(f"    {line}\n" for line in body.split("\n"))
    graph = build_graph(f"def f({params}):\n{lines}")
    loops = find_loops(graph)
    where = {lp.header: f"{lp.kind}@{lp.line}" for lp in loops}
    return [(c.name, c.size, c.kind == "sort", where.get(c.loop)) for c in call_costs(graph, loops)]


def complexity(body, params="xs, n"):
    lines = "".join(f"    {line}\n" for line in body.split("\n"))
    return estimate_complexity(build_graph(f"def f({params}):\n{lines}"))


# --- which calls are costed --------------------------------------------------------


@pytest.mark.parametrize(
    "body, expected",
    [
        ("return sorted(xs)", [("sorted", 1, True, None)]),
        ("xs.sort()", [(".sort", 1, True, None)]),
        ("return sum(xs)", [("sum", 1, False, None)]),
        ("return sum(x * x for x in xs)", [("sum", 1, False, None)]),
        ("return max(xs)", [("max", 1, False, None)]),
        ("return set(xs)", [("set", 1, False, None)]),
        ("return xs.index(n)", [(".index", 1, False, None)]),
        ("return ' '.join(xs)", [(".join", 1, False, None)]),
        ("ys = []\nys.extend(xs)", [(".extend", 1, False, None)]),
    ],
)
def test_costed_calls(body, expected):
    assert calls(body) == expected


@pytest.mark.parametrize(
    "body",
    [
        "return len(xs)",                       # constant time
        "return max(n, 1)",                     # compares two values
        "return sorted([3, 1, 2])",             # a literal of constant size
        "a, b = list(map(int, input().split()))",  # unpacked: exactly two items
        "return xs.remove(n)",                  # depends on the type: not costed yet
        "return n in xs",                       # depends on the type: not costed yet
        "g = lambda: sorted(xs)",               # inside a lambda: not run here
    ],
)
def test_calls_not_costed(body):
    assert calls(body) == []


@pytest.mark.parametrize(
    "body",
    [
        "a = list(map(int, input().split()))",
        "s = sum(map(int, input().split()))",
        "import sys\na = list(sys.stdin.readline().split())",
        "rd = lambda: map(int, input().split())\na = list(rd())",
    ],
)
def test_passes_over_input_as_it_is_read_are_not_costed(body):
    # n measures the whole input, so reading it is not costed line by line
    assert calls(body, params="") == []


def test_sorting_input_as_it_is_read_is_costed():
    assert calls("a = sorted(map(int, input().split()))", params="") == [
        ("sorted", 1, True, None)
    ]


def test_input_once_read_is_costed_when_used():
    assert calls("a = list(map(int, input().split()))\nb = list(a)", params="") == [
        ("list", 1, False, None)
    ]


# --- which loop runs a call -----------------------------------------------------------


def test_call_in_loop_body_runs_every_iteration():
    assert calls("for x in xs:\n    print(xs.index(x))") == [(".index", 1, False, "for@2")]


def test_call_in_for_header_runs_once():
    assert calls("for x in sorted(xs):\n    print(x)") == [("sorted", 1, True, None)]


def test_call_in_while_condition_runs_every_iteration():
    assert calls("while sum(xs) > n:\n    xs.pop()") == [("sum", 1, False, "while@2")]


def test_call_in_comprehension_element_runs_every_iteration():
    assert calls("return [sum(r) for r in xs]") == [("sum", 1, False, "comprehension@2")]


# --- combined with loops -----------------------------------------------------------


@pytest.mark.parametrize(
    "body, expected",
    [
        ("return sorted(xs)", "O(n log n)"),
        ("xs.sort()\nfor x in xs:\n    print(x)", "O(n log n)"),
        ("for x in sorted(xs):\n    print(x)", "O(n log n)"),
        ("for x in xs:\n    print(xs.index(x))", "O(n^2)"),
        ("for x in xs:\n    print(sorted(xs))", "O(n^2)"),
        ("return [sum(r) for r in xs]", "O(n^2)"),
        ("return max(xs) - min(xs)", "O(n)"),
        ("for x in xs:\n    n = max(n, x)", "O(n)"),
    ],
)
def test_complexity_with_calls(body, expected):
    assert complexity(body) == expected


def test_call_of_unknown_size_makes_the_function_unknown():
    estimate = analyse(build_graph("def f():\n    return sorted(DATA)\n"))
    assert estimate.complexity == "unknown"
    assert estimate.reason.startswith("line 2: sorted goes through `DATA`")


def test_explanation_names_the_call():
    estimate = analyse(build_graph("def f(xs):\n    for x in xs:\n        print(xs.index(x))\n"))
    assert estimate.reason == "for at line 2 (O(n)) > .index at line 3 (O(n))"


def test_costs_can_be_left_out():
    graph = build_graph("def f(xs):\n    return sorted(xs)\n")
    assert analyse(graph, builtin_costs=False).complexity == "O(1)"


def test_item_assignment_keeps_the_size_of_the_list():
    # CodeComplex program 2350: b[i] = 2 changes an item, not the list
    body = "b = list(xs)\nb[b.index(n)] = 2\nreturn sorted(b)"
    assert complexity(body) == "O(n log n)"


@pytest.mark.parametrize(
    "body, expected",
    [
        ("i = bisect_left(xs, n)", "O(log n)"),
        ("for x in xs:\n    i = bisect.bisect_right(xs, x)", "O(n log n)"),
        ("h = []\nfor x in xs:\n    heappush(h, x)", "O(n log n)"),
        ("h = list(xs)\nheapq.heapify(h)\nwhile h:\n    print(heapq.heappop(h))", "unknown"),
        ("for x in xs:\n    insort(xs, x)", "O(n^2)"),
    ],
)
def test_bisect_and_heapq(body, expected):
    assert complexity(body) == expected


@pytest.mark.parametrize(
    "header, body, expected",
    [
        ("def f(xs, n):", "for i in range(n):\n    if i in xs[:i]:\n        pass", "O(n^2)"),
        ("def f(xs: list[int]):", "for x in xs:\n    if x in xs:\n        pass", "O(n^2)"),
        ("def f(xs: 'List[int]', *rest):", "for x in xs:\n    if x in rest:\n        pass",
         "O(n^2)"),
        ("def f(xs: list, seen: set[int]):", "for x in xs:\n    if x in seen:\n        pass",
         "O(n)"),
        ("def f(xs: Sequence[str]):", "for x in xs:\n    xs.index(x)", "O(n^2)"),
        ("def f(xs):", "for x in xs:\n    if x in xs:\n        pass", "O(n)"),  # no hint
    ],
)
def test_container_kind_from_slices_and_type_hints(header, body, expected):
    source = header + "\n" + "".join(f"    {line}\n" for line in body.split("\n"))
    assert estimate_complexity(build_graph(source)) == expected
