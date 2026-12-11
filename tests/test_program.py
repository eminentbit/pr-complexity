"""Whole-file analysis: calls to the file's own functions, globals, return values."""

import textwrap

from pr_complexity.graphs import build_graph
from pr_complexity.program import analyse_program


def program(source):
    return analyse_program(textwrap.dedent(source))


def top(source):
    return program(source).top_level.complexity


# --- calls to own functions --------------------------------------------------------


def test_call_costs_what_the_callee_costs():
    assert top("""
        def total(xs):
            s = 0
            for x in xs:
                s += x
            return s
        a = list(map(int, input().split()))
        print(total(a))
    """) == "O(n)"


def test_call_in_a_loop_multiplies():
    assert top("""
        def count(xs, v):
            return sum(1 for x in xs if x == v)
        a = list(map(int, input().split()))
        for v in a:
            print(count(a, v))
    """) == "O(n^2)"


def test_calls_chain_callee_first():
    result = program("""
        def inner(xs):
            return sorted(xs)
        def outer(xs):
            for x in xs:
                inner(xs)
        def main():
            outer(list(map(int, input().split())))
        main()
    """)
    assert result.functions["inner"].complexity == "O(n log n)"
    assert result.functions["outer"].complexity == "O(n^2)"  # n^2 log n has no class
    assert result.top_level.complexity == "O(n^2)"


def test_main_guard_is_followed():
    assert top("""
        def main():
            n = int(input())
            for i in range(n):
                print(i)
        if __name__ == "__main__":
            main()
    """) == "O(n)"


def test_method_calls_are_not_resolved():
    assert top("""
        def sort(xs):
            return sorted(xs)
        xs = [3, 1, 2]
        xs.sort()
    """) == "O(1)"  # xs is a constant-size literal; .sort is the list method


def test_names_defined_twice_are_not_resolved():
    result = program("""
        class A:
            def f(self, xs):
                return sorted(xs)
        def f(xs):
            return xs
        f(list(map(int, input().split())))
    """)
    assert result.top_level.complexity == "O(1)"


# --- recursion (D2) ----------------------------------------------------------------


def test_call_to_a_recursive_function_is_unknown():
    estimate = program("""
        def fact(n):
            return 1 if n < 2 else n * fact(n - 1)
        print(fact(int(input())))
    """).top_level
    assert estimate.complexity == "unknown"
    assert "calls fact" in estimate.reason and "recursive call at line 3" in estimate.reason


def test_mutual_recursion_is_unknown():
    result = program("""
        def ping(n):
            return pong(n - 1) if n else 0
        def pong(n):
            return ping(n - 1) if n else 0
        ping(int(input()))
    """)
    assert result.functions["ping"].complexity == "unknown"
    assert result.functions["pong"].complexity == "unknown"
    assert "recursion through" in result.functions["ping"].reason + result.functions["pong"].reason
    assert result.top_level.complexity == "unknown"


# --- sizes between functions -------------------------------------------------------


def test_function_reads_a_global():
    assert program("""
        n = int(input())
        def work():
            for i in range(n):
                print(i)
        work()
    """).functions["work"].complexity == "O(n)"


def test_global_unknown_to_the_file_stays_unknown():
    assert program("""
        from data import n
        def work():
            for i in range(n):
                print(i)
    """).functions["work"].complexity == "unknown"


def test_size_of_a_returned_value():
    assert top("""
        def read():
            return list(map(int, input().split()))
        a = read()
        for x in a:
            for y in a:
                print(x, y)
    """) == "O(n^2)"


def test_constant_return_value():
    assert top("""
        def lucky():
            out = []
            for d in range(1, 4):
                out.append(d)
            return out
        n = int(input())
        for x in lucky():
            print(n % x)
    """) == "O(1)"


def test_generator_return_size_is_unknown():
    assert top("""
        def gen(n):
            for i in range(n):
                yield i
        for x in gen(int(input())):
            print(x)
    """) == "unknown"


# --- line numbers ------------------------------------------------------------------


def test_line_numbers_are_the_files():
    result = program("""
        def count(xs):
            c = 0
            for x in xs:
                c += 1
            return c
        a = list(map(int, input().split()))
        for v in a:
            print(count(a))
    """)
    assert result.functions["count"].reason == "for at line 4 (O(n))"
    assert result.top_level.reason == "for at line 8 (O(n)) > count() at line 9 (O(n))"


def test_build_graph_first_line():
    graph = build_graph("def f(xs):\n    for x in xs:\n        print(x)\n", first_line=10)
    assert graph.find("for_statement", "syntax")[0].line == 11


# --- methods calling each other through self ---------------------------------------


def test_self_method_calls_are_costed():
    result = program("""
        class Solver:
            def __init__(self, xs):
                self.xs = xs
            def count(self, v):
                return sum(1 for x in self.xs if x == v)
            def run(self):
                for x in self.xs:
                    print(self.count(x))
    """)
    assert result.functions["Solver.count"].complexity == "O(n)"
    assert result.functions["Solver.run"].complexity == "O(n^2)"
    assert result.functions["Solver.run"].reason.endswith("count() at line 9 (O(n))")


def test_recursive_method_through_self():
    assert program("""
        class T:
            def depth(self, node):
                return 1 + max(self.depth(c) for c in node.children)
    """).functions["T.depth"].complexity == "unknown"


def test_calls_on_other_objects_are_not_resolved():
    result = program("""
        class A:
            def work(self, xs):
                return sorted(xs)
        def f(a, xs):
            return a.work(xs)
    """)
    assert result.functions["f"].complexity == "O(1)"
