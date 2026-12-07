"""The worst-case time-complexity class of one function (T3.3).

Each loop costs its bound (bounds.py) times the cost of the most expensive
loop directly inside it; the function costs as much as its most expensive
top-level loop. So nested loops multiply (n * n = n^2, n * log n =
n log n) and loops in sequence take the larger.

The result is "unknown" when any loop has an unknown bound, or when the
function calls itself (decision D2: recursion is detected, not estimated).
Retry loops, ``while True:`` around a ``try`` that leaves the loop on
success, are skipped and count as running once, as agreed with my
supervisor: how often they repeat depends on run-time failures.

Calls are not costed yet: ``sorted(xs)`` inside a function counts as a
single step until the cost table for built-in calls (T3.4) is added.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .bounds import Bound, loop_bounds
from .graphs import ProgramGraph
from .loops import Loop, _in_nested_scope, _root_function, _syntax_parents, find_loops

COMPLEXITY_CLASSES = (
    "O(1)", "O(log n)", "O(n)", "O(n log n)", "O(n^2)", "O(n^3)", "exponential", "unknown",
)
UNKNOWN = "unknown"


@dataclass(frozen=True, order=True)
class Cost:
    """n^degree * (log n)^logs, or exponential. Ordered by growth."""

    exponential: bool = False
    degree: int = 0
    logs: int = 0

    def times(self, other: Cost) -> Cost:
        return Cost(self.exponential or other.exponential,
                    self.degree + other.degree, self.logs + other.logs)

    def complexity(self) -> str:
        """The class among COMPLEXITY_CLASSES (the classes CodeComplex uses).

        log^2 n and n^2 log n have no class of their own and go to the
        nearest one with the same power of n; n^4 and above are unknown.
        """
        if self.exponential:
            return "exponential"
        if self.degree == 0:
            return "O(1)" if self.logs == 0 else "O(log n)"
        if self.degree == 1:
            return "O(n)" if self.logs == 0 else "O(n log n)"
        if self.degree == 2:
            return "O(n^2)"
        if self.degree == 3:
            return "O(n^3)"
        return UNKNOWN


ONE = Cost()


def cost_of(bound: Bound) -> Cost | None:
    if bound.kind == "exp":
        return Cost(exponential=True)
    if bound.kind == "log":
        return Cost(logs=1)
    if bound.kind == "poly":
        return Cost(degree=bound.degree)
    return None


@dataclass
class Estimate:
    """The class of one function, and why."""

    complexity: str
    reason: str
    cost: Cost | None = None
    loops: list[Loop] = field(default_factory=list)
    bounds: dict[int, Bound] = field(default_factory=dict)
    skipped: list[int] = field(default_factory=list)  # lines of skipped retry loops


def analyse(graph: ProgramGraph, input_funcs: frozenset[str] = frozenset()) -> Estimate:
    """Estimate the worst-case time complexity of the function in ``graph``.

    ``input_funcs`` names functions of the same file that read input (see
    :func:`pr_complexity.bounds.input_functions`).
    """
    recursive_line = _recursive_call_line(graph)
    if recursive_line is not None:
        return Estimate(UNKNOWN, f"recursive call at line {recursive_line}, not estimated (D2)")

    loops = find_loops(graph)
    bounds = loop_bounds(graph, loops, input_funcs)
    retry = {lp.header for lp in loops if _is_retry_loop(graph, lp)}

    for lp in loops:
        if lp.header not in retry and cost_of(bounds[lp.header]) is None:
            return Estimate(UNKNOWN, f"line {lp.line}: {bounds[lp.header].reason}",
                            None, loops, bounds)

    children: dict[int | None, list[Loop]] = {}
    for lp in loops:
        children.setdefault(lp.parent, []).append(lp)

    def cost(loop: Loop) -> Cost:
        inner = max((cost(c) for c in children.get(loop.header, [])), default=ONE)
        own = ONE if loop.header in retry else cost_of(bounds[loop.header])
        return own.times(inner)

    tops = children.get(None, [])
    total = max((cost(lp) for lp in tops), default=ONE)
    skipped = [lp.line for lp in loops if lp.header in retry]
    return Estimate(total.complexity(), _explain(total, tops, children, bounds, retry),
                    total, loops, bounds, skipped)


def estimate_complexity(graph: ProgramGraph, input_funcs: frozenset[str] = frozenset()) -> str:
    """Return the worst-case time-complexity class of one function."""
    return analyse(graph, input_funcs).complexity


# --------------------------------------------------------------------------
# Explanations
# --------------------------------------------------------------------------


def _explain(total: Cost, tops, children, bounds, retry) -> str:
    if not tops:
        return "no loops"

    def chain(loop: Loop) -> list[Loop]:
        """The most expensive path of nested loops starting at this one."""
        kids = children.get(loop.header, [])
        if not kids:
            return [loop]
        best = max(kids, key=lambda c: _path_cost(c, children, bounds, retry))
        return [loop, *chain(best)]

    worst = max(tops, key=lambda lp: _path_cost(lp, children, bounds, retry))
    parts = []
    for lp in chain(worst):
        bound = "skipped retry loop" if lp.header in retry else str(bounds[lp.header])
        parts.append(f"{lp.kind} at line {lp.line} ({bound})")
    return " > ".join(parts)


def _path_cost(loop: Loop, children, bounds, retry) -> Cost:
    inner = max((_path_cost(c, children, bounds, retry) for c in children.get(loop.header, [])),
                default=ONE)
    own = ONE if loop.header in retry else (cost_of(bounds[loop.header]) or ONE)
    return own.times(inner)


# --------------------------------------------------------------------------
# Recursion and retry loops
# --------------------------------------------------------------------------


def _recursive_call_line(graph: ProgramGraph) -> int | None:
    """Line of a call from the function to itself (f(...) or self.f(...))."""
    parents = _syntax_parents(graph)
    root = _root_function(graph, parents)
    if root is None:
        return None
    children: dict[int, list[int]] = {}
    for child, parent in parents.items():
        children.setdefault(parent, []).append(child)
    name_tokens = [c for c in children.get(root, []) if graph.nodes[c].kind == "token"
                   and graph.nodes[c].label not in ("def", "async", "(", ")", ":")]
    if not name_tokens:
        return None
    name = graph.nodes[min(name_tokens, key=lambda c: graph.nodes[c].column or 0)].label
    if name == "__module__":
        return None
    for call in graph.find("call", "syntax"):
        if _in_nested_scope(call.id, parents, root, graph):
            continue
        kids = sorted(children.get(call.id, []),
                      key=lambda c: (graph.nodes[c].line or 0, graph.nodes[c].column or 0))
        if not kids:
            continue
        func = graph.nodes[kids[0]]
        if func.kind == "token" and func.label == name:
            return call.line
        if func.label == "attribute":
            parts = sorted(children.get(func.id, []),
                           key=lambda c: (graph.nodes[c].line or 0, graph.nodes[c].column or 0))
            labels = [graph.nodes[p].label for p in parts]
            if len(labels) == 3 and labels[0] in ("self", "cls") and labels[2] == name:
                return call.line
    return None


def _is_retry_loop(graph: ProgramGraph, loop: Loop) -> bool:
    """``while True:`` (or ``while 1:``) whose body has a ``try`` that leaves
    the loop with break or return on success."""
    if loop.kind != "while":
        return False
    parents = _syntax_parents(graph)
    children: dict[int, list[int]] = {}
    for child, parent in parents.items():
        children.setdefault(parent, []).append(child)

    def kids(node_id):
        return sorted(children.get(node_id, []),
                      key=lambda c: (graph.nodes[c].line or 0, graph.nodes[c].column or 0))

    header_kids = kids(loop.header)
    condition = next((graph.nodes[k] for k in header_kids[1:2]), None)
    if condition is None or condition.label not in ("True", "1"):
        return False

    def descendants(node_id):
        """Nodes under node_id, not entering nested loops or functions."""
        stack = list(children.get(node_id, []))
        while stack:
            n = stack.pop()
            yield n
            if graph.nodes[n].label not in ("for_statement", "while_statement",
                                            "function_definition", "lambda"):
                stack.extend(children.get(n, []))

    for node in descendants(loop.header):
        if graph.nodes[node].label != "try_statement":
            continue
        body = next((k for k in kids(node) if graph.nodes[k].label == "block"), None)
        if body is not None and any(graph.nodes[d].label in ("break_statement", "return_statement")
                                    for d in descendants(body)):
            return True
    return False
