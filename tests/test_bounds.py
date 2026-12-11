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


def test_list_filled_in_two_nested_loops_holds_n_squared_items():
    source = ("pairs = []\nfor a in xs:\n    for b in xs:\n        pairs.append((a, b))\n"
              "for p in pairs:\n    print(p)")
    assert bounds_of("def f(xs):\n" + "".join(f"    {s}\n" for s in source.split("\n"))) == [
        "O(n)", "O(n)", "O(n^2)"
    ]


def test_list_filled_by_a_constant_loop_inside_a_loop_grows_once():
    source = ("ys = []\nfor x in xs:\n    for d in range(3):\n        ys.append(x + d)\n"
              "for y in ys:\n    print(y)")
    assert bounds_of("def f(xs):\n" + "".join(f"    {s}\n" for s in source.split("\n"))) == [
        "O(n)", "O(1)", "O(n)"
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


def test_and_condition_with_both_counters_moving_takes_the_smaller_bound():
    # j reaches 10 after 10 iterations, whatever n is
    source = "i = j = 0\nwhile i < n and j < 10:\n    i += 1\n    j += 1"
    assert one(source) == "O(1)"


def test_and_condition_needs_one_bounded_part():
    # the loop stops as soon as i reaches n, whatever xs holds
    assert one("i = 0\nwhile i < n and xs:\n    i += 1\n    xs.pop()") == "O(n)"


def test_and_condition_with_no_bounded_part_is_unknown():
    assert one("while xs and n:\n    xs.append(xs.pop())") == "unknown"


def test_or_condition_needs_both_parts_bounded():
    assert one("i = 0\nwhile i < n or xs:\n    i += 1\n    xs.append(xs.pop())") == "unknown"
    assert one("i = j = 0\nwhile i < n or j < n:\n    i += 1\n    j += 1") == "O(n)"


@pytest.mark.parametrize(
    "condition, update",
    [
        ("r - l > 1", "mid = (l + r) // 2"),
        ("h > l + 1", "mid = l + (h - l) // 2"),
        ("abs(r - l) > 1e-9", "mid = (l + r) / 2"),
    ],
)
def test_binary_search_in_other_forms(condition, update):
    names = sorted(set("lrh") & set(condition))
    lo, hi = names[0], names[-1]
    if lo == "h":
        lo, hi = "l", "h"
    body = (f"{lo}, {hi} = 0, n\nwhile {condition}:\n    {update}\n"
            f"    if ok(mid):\n        {hi} = mid\n    else:\n        {lo} = mid")
    assert one(body) == "O(log n)"


def test_step_the_loop_never_changes():
    assert one("lo = n\nval = int(input())\nwhile lo >= 0:\n    lo -= val") == "O(n)"


def test_step_that_changes_in_the_loop_is_not_a_step():
    assert one("lo = n\nval = 1\nwhile lo >= 0:\n    lo -= val\n    val -= 1") == "unknown"


def test_geometric_growth_by_a_power():
    # k-th digit problems: the block sizes grow ten times each round
    body = "total, k = 9, 1\nwhile n > total:\n    total += 9 * 10 ** k * (k + 1)\n    k += 1"
    assert one(body) == "O(log n)"


def test_geometric_growth_by_a_multiplied_name():
    body = "p, m = 9, 9\nwhile n > p:\n    m *= 10\n    p = p + m"
    assert one(body) == "O(log n)"


def test_scan_through_a_list():
    assert one("i = 0\nwhile xs[i] != n:\n    i += 1") == "O(n)"


def test_scan_with_a_list_that_changes_is_unknown():
    assert one("i = 0\nwhile xs[i] != n:\n    i += 1\n    xs.append(i)") == "unknown"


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
        "while xs:\n    x = xs.pop()\n    xs.extend(f(x))",  # a work list that grows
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


# --- input aliases, pow and itertools -------------------------------------------------


def test_input_aliases_at_module_level():
    source = ("import sys\nI = lambda: map(int, input().split())\nrl = sys.stdin.readline\n"
              "n, = I(); ii = lambda: int(rl())\nx = 5\n")
    assert input_functions(source) == {"I", "rl", "ii"}


def test_pow_with_a_constant_exponent():
    assert one("for i in range(pow(n, 2)):\n    print(i)") == "O(n^2)"


def test_pow_with_a_modulus_is_smaller_than_the_modulus():
    assert one("for i in range(pow(n, n, 7)):\n    print(i)") == "O(1)"


@pytest.mark.parametrize(
    "iterable, expected",
    [
        ("combinations(xs, 2)", "O(n^2)"),
        ("itertools.combinations(xs, 3)", "O(n^3)"),
        ("combinations(xs, n)", "O(2^n)"),
        ("permutations(xs)", "O(2^n)"),
        ("product(xs, repeat=2)", "O(n^2)"),
        ("product('ab', repeat=n)", "O(2^n)"),
        ("combinations([1, 2, 3], 2)", "O(1)"),
    ],
)
def test_itertools_sizes(iterable, expected):
    assert one(f"for c in {iterable}:\n    print(c)") == expected


@pytest.mark.parametrize(
    "body, expected",
    [
        ("h = list(xs)\nwhile h:\n    print(heappop(h))", "O(n)"),
        ("q = list(xs)\nwhile len(q) > 0:\n    x = q.pop()", "O(n)"),
        ("q = deque(xs)\nwhile q:\n    x = q.popleft()\n    q.append(x)", "unknown"),
        ("q = list(xs)\nwhile q:\n    if n:\n        q.pop()", "unknown"),
        ("h = list(xs)\nwhile h:\n    x = heappop(h)\n    heappush(h, x - 1)", "unknown"),
        ("q = [1, 2, 3]\nwhile q:\n    q.pop()", "O(1)"),
    ],
)
def test_loop_that_empties_a_container(body, expected):
    assert one(body) == expected


def test_and_condition_takes_the_part_that_always_moves():
    # CodeComplex program 1870: i reaches 26 at the latest
    body = "i = cnt = 0\nwhile i < 26 and cnt < n:\n    if xs[i]:\n        cnt += 1\n    i += 1"
    assert one(body) == "O(1)"


def test_merge_loop_takes_the_larger_part():
    body = ("i = j = 0\nwhile i < len(xs) and j < n:\n    if xs[i] < j:\n        i += 1\n"
            "    else:\n        j += 1")
    assert one(body) == "O(n)"


# --- loop coverage round (11 December) ---------------------------------------------


@pytest.mark.parametrize(
    "body, expected",
    [
        # 1. divided on every change, whatever the comparison
        ("i = int(input())\nwhile n % i == 0:\n    n //= i", "O(log n)"),
        ("i = int(input())\nwhile n % i == 0:\n    n = n / i", "O(log n)"),
        ("while n % 3 == 0:\n    n = n - 1", "unknown"),  # not a division
        # 4. a container emptied, in more forms
        ("while len(xs[n]) > 2:\n    xs[n].pop()", "O(n)"),
        ("t = n\nwhile len(xs) >= t:\n    xs.pop()", "O(n)"),
        ("while len(xs) > n:\n    xs.pop()\n    n = f(n)", "unknown"),  # the limit changes
        ("q = [list(xs)]\nwhile len(q[0]) > 0:\n    q[0].pop()\n    q[0].append(1)", "unknown"),
        # 5. marking an entry on every iteration
        ("u = [1] * n\ni = 0\nwhile u[i] == 1:\n    u[i] = 2\n    i = xs[i]", "O(n)"),
        ("seen = [False] * n\nx = 0\nwhile not seen[x]:\n    seen[x] = True\n    x = xs[x]",
         "O(n)"),
        ("u = [1] * n\ni = 0\nwhile u[i] == 1:\n    i = xs[i]\n    u[i] = 2", "unknown"),
        ("u = [1] * n\ni = 0\nwhile u[i] == 1:\n    u[i] = 1\n    i = xs[i]", "unknown"),
        ("u = [1] * n\ni = 0\nwhile u[i] == 1:\n    if i:\n        u[i] = 2\n    i = xs[i]",
         "unknown"),
    ],
)
def test_coverage_round_while_rules(body, expected):
    assert one(body) == expected


@pytest.mark.parametrize(
    "body, expected",
    [
        # 3. while True left by a break: bounded as `while not C`
        ("i = 0\nwhile True:\n    if i >= n:\n        break\n    i += 1", "O(n)"),
        ("i = 1\nwhile True:\n    if i > n:\n        return i\n    i *= 2", "O(log n)"),
        ("while True:\n    if not xs:\n        break\n    xs.pop()", "O(n)"),
        ("i = 0\nwhile True:\n    if i >= n:\n        break\n    else:\n        i += 1",
         "unknown"),  # the exit has an else: not taken on every iteration
        ("while True:\n    if f(n):\n        break", "unknown"),
    ],
)
def test_while_true_with_a_break(body, expected):
    assert one(body) == expected


def test_variable_step_is_bounded_by_the_span():
    assert one("k = int(input())\nfor j in range(0, n, k):\n    print(j)") == "O(n)"


def test_harmonic_step():
    # for i in 1..n, j steps by i: n/1 + n/2 + ... = n log n in total
    assert bounds_of(
        "def f(n):\n    for i in range(1, n + 1):\n        for j in range(i, n + 1, i):\n"
        "            print(i, j)\n") == ["O(n)", "O(log n)"]


def test_harmonic_needs_a_positive_step():
    # i can be 0 here, so the inner loop is only bounded by its span
    assert bounds_of(
        "def f(n):\n    for i in range(n):\n        for j in range(i, n, i or 1):\n"
        "            print(j)\n")[1] == "O(n)"
