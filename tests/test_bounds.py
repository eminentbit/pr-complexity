"""Loop bounds (T3.2): how many times each loop can run."""

from pathlib import Path

import pytest

from pr_complexity.bounds import input_functions, loop_bounds
from pr_complexity.graphs import build_graph, wrap_module
from pr_complexity.loops import find_loops


def bounds_of(source):
    """str(bound) of every loop, in source order."""
    graph = build_graph(source)
    loops = find_loops(graph)
    bounds = loop_bounds(graph, loops)
    return [str(bounds[lp.header]) for lp in loops]


def one(body, params="xs, n"):
    """Bound of the single loop in a function with the given body."""
    lines = "".join(f"    {line}\n" for line in body.split("\n"))
    (bound,) = bounds_of(f"def f({params}):\n{lines}")
    return bound


# --- for loops ------------------------------------------------------------------


@pytest.mark.parametrize(
    "header, expected",
    [
        ("for x in xs:", "O(n)"),
        ("for i in range(n):", "O(n)"),
        ("for i in range(len(xs)):", "O(n)"),
        ("for i in range(1, n + 1):", "O(n)"),
        ("for i in range(0, n, 2):", "O(n)"),
        ("for i in range(n - 1, -1, -1):", "O(n)"),
        ("for i in range(10):", "O(1)"),
        ("for c in 'abc':", "O(1)"),
        ("for d in [(0, 1), (1, 0)]:", "O(1)"),
        ("for i, x in enumerate(xs):", "O(n)"),
        ("for a, b in zip(xs, xs[1:]):", "O(n)"),
        ("for x in sorted(xs):", "O(n)"),
        ("for k, v in xs.items():", "O(n)"),
        ("for i in range(n * n):", "O(n^2)"),
        ("for i in range(n ** 2):", "O(n^2)"),
        ("for i in range(n % 3):", "O(1)"),
        ("for mask in range(1 << n):", "O(2^n)"),
        ("for mask in range(2 ** n):", "O(2^n)"),
        ("for mask in range(1 << 10):", "O(1)"),
    ],
)
def test_for_loop(header, expected):
    assert one(f"{header}\n    print(1)") == expected


@pytest.mark.parametrize(
    "header",
    [
        "for i in range(int(n ** 0.5)):",  # square root: no class for it
        "for x in helper(xs):",  # an unknown function
    ],
)
def test_for_loop_unknown(header):
    assert one(f"{header}\n    print(1)") == "unknown"


def test_bound_follows_assignments_to_the_parameter():
    assert one("m = len(xs) - 1\nfor i in range(m):\n    print(i)") == "O(n)"


def test_bound_follows_tuple_assignment():
    assert one("a, b = 0, len(xs)\nfor i in range(a, b):\n    print(i)") == "O(n)"


def test_name_with_no_visible_definition_is_unknown():
    # imported names and globals are not followed
    assert one("for c in digits[::-1]:\n    print(c)") == "unknown"


def test_constant_local_list():
    assert one("moves = [1, 2, 3]\nfor m in moves:\n    print(m)") == "O(1)"


def test_list_built_by_appending_in_a_loop_grows():
    source = "ys = []\nfor x in xs:\n    ys.append(x)\nfor y in ys:\n    print(y)"
    assert bounds_of("def f(xs):\n" + "".join(f"    {s}\n" for s in source.split("\n"))) == [
        "O(n)", "O(n)"
    ]


def test_list_appended_outside_loops_stays_constant():
    assert one("ys = []\nys.append(1)\nys.append(2)\nfor y in ys:\n    print(y)") == "O(1)"


def test_list_filled_by_a_constant_loop_stays_constant():
    # CodeComplex program 1299: the list never holds more than 11 items
    source = "ys = []\nfor i in range(1, 12):\n    ys.append(i)\nfor y in ys:\n    print(y)"
    assert bounds_of("def f(xs):\n" + "".join(f"    {s}\n" for s in source.split("\n"))) == [
        "O(1)", "O(1)"
    ]


def test_dict_filled_in_a_loop_grows():
    source = "d = {}\nfor x in xs:\n    d[x] = 1\nfor k in d:\n    print(k)"
    assert bounds_of("def f(xs):\n" + "".join(f"    {s}\n" for s in source.split("\n"))) == [
        "O(n)", "O(n)"
    ]


def test_accumulator_grows_with_its_loop():
    source = "s = 0\nfor x in xs:\n    s += 1\nfor i in range(s):\n    print(i)"
    assert bounds_of("def f(xs):\n" + "".join(f"    {s}\n" for s in source.split("\n"))) == [
        "O(n)", "O(n)"
    ]


def test_repeated_multiplication_is_unknown():
    source = "p = 1\nfor x in xs:\n    p *= 2\nfor i in range(p):\n    print(i)"
    assert bounds_of("def f(xs):\n" + "".join(f"    {s}\n" for s in source.split("\n"))) == [
        "O(n)", "unknown"
    ]


def test_values_read_from_input_count_as_n():
    source = "k = int(input())\nfor i in range(k):\n    print(i)"
    assert one(source, params="") == "O(n)"
    source = "a = list(map(int, input().split()))\nfor x in a:\n    print(x)"
    assert one(source, params="") == "O(n)"
    source = "n, m = map(int, input().split())\nfor i in range(m):\n    print(i)"
    assert one(source, params="") == "O(n)"


def test_raw_input_counts_as_input():
    assert one("k = int(raw_input())\nfor i in range(k):\n    print(i)", params="") == "O(n)"


def test_input_aliases():
    assert one("ti = input\nk = int(ti())\nfor i in range(k):\n    print(i)", params="") == "O(n)"
    source = "I = lambda: map(int, input().split())\nn, m = I()\nfor i in range(m):\n    print(i)"
    assert one(source, params="") == "O(n)"
    source = "ma = map\nn = sum(ma(int, input().split()))\nfor i in range(n):\n    print(i)"
    assert one(source, params="") == "O(n)"


def test_input_helper_functions_in_the_same_file():
    program = (
        "def ii():\n    return int(input())\n\n"
        "def total(xs):\n    return sum(xs)\n\n"
        "n = ii()\nfor i in range(n):\n    print(i)\n"
    )
    helpers = input_functions(program)
    assert helpers == {"ii"}
    graph = build_graph(wrap_module(program))
    loops = find_loops(graph)
    assert [str(b) for b in loop_bounds(graph, loops, helpers).values()] == ["O(n)"]
    assert [str(b) for b in loop_bounds(graph, loops).values()] == ["unknown"]


def test_comprehension_bounds():
    assert bounds_of("def f(xs):\n    return [x for x in xs]\n") == ["O(n)"]
    assert bounds_of("def f(xs):\n    return [d for d in (1, 2)]\n") == ["O(1)"]


def test_nested_loop_over_outer_variable():
    # the inner range grows with i, which grows with n
    assert bounds_of(
        "def f(n):\n    for i in range(n):\n        for j in range(i):\n            print(j)\n"
    ) == ["O(n)", "O(n)"]


# --- while loops ----------------------------------------------------------------


@pytest.mark.parametrize(
    "body, expected",
    [
        ("while n > 1:\n    n //= 2", "O(log n)"),
        ("while n > 0:\n    n = n // 2", "O(log n)"),
        ("while n:\n    n >>= 1", "O(log n)"),
        ("while n > 0:\n    n -= 1", "O(n)"),
        ("while n:\n    n -= 1", "O(n)"),
        ("i = 0\nwhile i < n:\n    i += 1", "O(n)"),
        ("i = 0\nwhile i < len(xs):\n    i += 2", "O(n)"),
        ("i = 0\nwhile n > i:\n    i += 1", "O(n)"),
        ("i = 1\nwhile i < n:\n    i *= 2", "O(log n)"),
        ("i = 1\nwhile i <= n:\n    i = i * 2", "O(log n)"),
        ("i = 0\nwhile i < 10:\n    i += 1", "O(1)"),
        ("k = 100\nwhile k > 1:\n    k //= 2", "O(1)"),
        ("m = 1 << n\nwhile m > 1:\n    m //= 2", "O(n)"),  # halving 2^n takes n steps
    ],
)
def test_while_loop(body, expected):
    assert one(body) == expected


def test_and_condition_takes_the_larger_bound():
    source = "i = j = 0\nwhile i < n and j < 10:\n    i += 1\n    j += 1"
    assert one(source) == "O(n)"


def test_and_condition_with_an_unknown_part():
    assert one("i = 0\nwhile i < n and xs:\n    i += 1\n    xs.pop()") == "unknown"


def test_binary_search():
    source = (
        "lo, hi = 0, len(xs) - 1\n"
        "while lo <= hi:\n"
        "    mid = (lo + hi) // 2\n"
        "    if xs[mid] < n:\n"
        "        lo = mid + 1\n"
        "    else:\n"
        "        hi = mid - 1"
    )
    assert one(source) == "O(log n)"


def test_binary_search_with_shift_and_hi_equals_mid():
    source = (
        "lo, hi = 0, len(xs)\n"
        "while lo < hi:\n"
        "    mid = (lo + hi) >> 1\n"
        "    if xs[mid] < n:\n"
        "        lo = mid + 1\n"
        "    else:\n"
        "        hi = mid"
    )
    assert one(source) == "O(log n)"


@pytest.mark.parametrize(
    "body",
    [
        "while xs:\n    xs.pop()",  # a work list
        "while True:\n    n -= 1\n    if n < 0:\n        break",
        "i = 0\nwhile i < n:\n    i += 1\n    if i == 5:\n        i = 0",  # reset
        "i = 0\nwhile i < n:\n    print(i)",  # never changes
        "i = 0\nwhile i < n:\n    i += 1\n    n += 1",  # the limit moves too
        "i = 0\nwhile i * i <= n:\n    i += 1",  # square root
        "while n > 1:\n    n = n // 2 if n % 2 == 0 else 3 * n + 1",  # Collatz
    ],
)
def test_while_loop_unknown(body):
    assert one(body) == "unknown"


# --- whole programs ---------------------------------------------------------------


def test_script_with_input():
    source = "n = int(input())\nfor i in range(n):\n    print(i)\nwhile n > 1:\n    n //= 2\n"
    assert bounds_of(wrap_module(source)) == ["O(n)", "O(log n)"]


EXPECTED_BOUNDS = {
    "binary_search": ["O(log n)"],
    "constant_range": ["O(1)"],
    "for_parameter": ["O(n)"],
    "halving_while": ["O(log n)"],
    "input_bound": ["O(n)"],
    "loops_in_sequence": ["O(n)", "O(n)", "O(n)"],
    "merge_sort": ["unknown"],  # left and right come from recursive calls (D2)
    "nested_loops": ["O(n)", "O(n)"],
    "sorted_call": [],
}


def test_labelled_examples(single_example):
    name, source, _ = single_example
    assert bounds_of(source) == EXPECTED_BOUNDS[name]


DATA = Path(__file__).resolve().parent.parent / "data" / "codecomplex" / "python_data.jsonl"


@pytest.mark.dataset
@pytest.mark.skipif(not DATA.exists(), reason="run scripts/fetch_codecomplex.py first")
def test_codecomplex_bounds_run_everywhere():
    """Every loop of every CodeComplex graph gets a bound without an error."""
    from pr_complexity.datasets.codecomplex import load_codecomplex
    from pr_complexity.graphs import split_functions

    loops_seen = 0
    for program in load_codecomplex(DATA):
        helpers = input_functions(program.src)
        units = [wrap_module(program.src)] + [fn.source for fn in split_functions(program.src)]
        for source in units:
            graph = build_graph(source)
            loops = find_loops(graph)
            bounds = loop_bounds(graph, loops, helpers)
            assert set(bounds) == {lp.header for lp in loops}
            loops_seen += len(loops)
    assert loops_seen > 10_000
