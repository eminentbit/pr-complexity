"""The worst-case time-complexity class of one function (T3.3, T3.4).

Each loop costs its bound (bounds.py) times the most expensive step it runs
on every iteration: a loop inside it, or a built-in call such as
``sorted(xs)`` (n log n) or ``sum(xs)`` (n). The function costs as much as
its most expensive top-level step. So nested loops multiply (n * n = n^2,
n * log n = n log n) and steps in sequence take the larger.

The result is "unknown" when any loop bound or call cost is unknown, or
when the function calls itself (decision D2: recursion is detected, not
estimated). Retry loops, ``while True:`` around a ``try`` that leaves the
loop on success, are skipped and count as running once, as agreed with my
supervisor: how often they repeat depends on run-time failures.

Calls to the file's own functions cost what those functions cost (see
:mod:`pr_complexity.program`, which estimates them callee first).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

from .bounds import (
    EXP,
    NO_ENVIRONMENT,
    Bound,
    CallCost,
    Environment,
    call_costs,
    loop_bounds,
)
from .graphs import ProgramGraph
from .loops import (
    Loop,
    _in_nested_scope,
    _root_function,
    _syntax_parents,
    find_loops,
    loops_running,
)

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
    calls: list[CallCost] = field(default_factory=list)
    external: list = field(default_factory=list)  # ExternalCall (external.py), set by program.py


def analyse(graph: ProgramGraph, input_funcs: frozenset[str] = frozenset(),
            builtin_costs: bool = True,
            callees: Mapping[str, Estimate] | None = None,
            env: Environment = NO_ENVIRONMENT) -> Estimate:
    """Estimate the worst-case time complexity of the function in ``graph``.

    ``input_funcs`` names functions of the same file that read input (see
    :func:`pr_complexity.bounds.input_functions`). ``builtin_costs=False``
    leaves out the costs of built-in calls (T3.3 alone, for comparison).
    ``callees`` gives the estimates of the file's own functions by name
    (see :mod:`pr_complexity.program`); a call to one costs its estimate.
    ``env`` gives the sizes of the file's globals and of what its functions
    return.
    """
    loops = find_loops(graph)
    bounds = loop_bounds(graph, loops, input_funcs, env)
    calls = call_costs(graph, loops, input_funcs, env) if builtin_costs else []

    recursive_line = _recursive_call_line(graph)
    if recursive_line is not None:
        return Estimate(UNKNOWN, f"recursive call at line {recursive_line}, not estimated (D2)",
                        None, loops, bounds, calls=calls)
    retry = {lp.header for lp in loops if _is_retry_loop(graph, lp)}

    for lp in loops:
        if lp.header not in retry and cost_of(bounds[lp.header]) is None:
            return Estimate(UNKNOWN, f"line {lp.line}: {bounds[lp.header].reason}",
                            None, loops, bounds, calls=calls)
    for call in calls:
        if call_cost(call) is None:
            return Estimate(UNKNOWN, f"line {call.line}: {call.reason}",
                            None, loops, bounds, calls=calls)
    own_calls = _own_calls(graph, callees or {})
    for _node, line, name, _loop in own_calls:
        callee = callees[name]
        if callee.cost is None:
            return Estimate(UNKNOWN, f"line {line}: calls {name}, which is unknown: "
                            f"{callee.reason}", None, loops, bounds, calls=calls)

    # A tree of steps: each loop holds the loops and calls it runs on every iteration.
    steps: list[_Step] = [_Step(lp.header, lp.parent, f"{lp.kind} at line {lp.line}",
                                ONE if lp.header in retry else cost_of(bounds[lp.header]),
                                "skipped retry loop" if lp.header in retry
                                else str(bounds[lp.header]))
                          for lp in loops]
    steps += [_Step(c.node, c.loop, f"{c.name} at line {c.line}", call_cost(c),
                    call_cost(c).complexity()) for c in calls]
    steps += [_Step(node, loop, f"{name}() at line {line}", callees[name].cost,
                    callees[name].complexity) for node, line, name, loop in own_calls]
    children: dict[int | None, list[_Step]] = {}
    for step in steps:
        children.setdefault(step.parent, []).append(step)

    def total(step: _Step) -> Cost:
        return step.own.times(max((total(c) for c in children.get(step.key, [])), default=ONE))

    def chain(step: _Step) -> list[_Step]:
        kids = children.get(step.key, [])
        return [step, *chain(max(kids, key=total))] if kids else [step]

    tops = children.get(None, [])
    if not tops:
        return Estimate("O(1)", "no loops or costly calls", ONE, loops, bounds, calls=calls)
    worst = max(tops, key=total)
    cost = total(worst)
    reason = " > ".join(f"{s.what} ({s.shown})" for s in chain(worst))
    skipped = [lp.line for lp in loops if lp.header in retry]
    return Estimate(cost.complexity(), reason, cost, loops, bounds, skipped, calls)


def _own_calls(graph: ProgramGraph, callees: Mapping[str, Estimate]):
    """(node, line, name, loop running it) for each call to one of ``callees``."""
    if not callees:
        return []
    parents = _syntax_parents(graph)
    root = _root_function(graph, parents)
    children: dict[int, list[int]] = {}
    for child, parent in parents.items():
        children.setdefault(parent, []).append(child)
    found = []
    for call in graph.find("call", "syntax"):
        if _in_nested_scope(call.id, parents, root, graph):
            continue
        func = min(children.get(call.id, []),
                   key=lambda c: (graph.nodes[c].line or 0, graph.nodes[c].column or 0),
                   default=None)
        if func is not None and graph.nodes[func].kind == "token" \
                and graph.nodes[func].label in callees:
            found.append((call.id, call.line or 0, graph.nodes[func].label))
    placed = loops_running(graph, [node for node, _, _ in found])
    return [(node, line, name, placed[node]) for node, line, name in found]


@dataclass(frozen=True)
class _Step:
    key: int
    parent: int | None
    what: str
    own: Cost
    shown: str


def call_cost(call: CallCost) -> Cost | None:
    if call.size is None:
        return None
    if call.size >= EXP:
        return Cost(exponential=True)
    if call.kind == "log":
        return Cost(logs=1)
    return Cost(degree=call.size, logs=1 if call.kind == "sort" else 0)


def estimate_complexity(graph: ProgramGraph, input_funcs: frozenset[str] = frozenset()) -> str:
    """Return the worst-case time-complexity class of one function."""
    return analyse(graph, input_funcs).complexity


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
    # the function's name: the first token after `def` (a comment in the body
    # can also be a child of the definition, so order by line, then column)
    name_tokens = [c for c in children.get(root, []) if graph.nodes[c].kind == "token"
                   and graph.nodes[c].label not in ("def", "async", "(", ")", ":")
                   and not graph.nodes[c].label.startswith("#")]
    if not name_tokens:
        return None
    name = graph.nodes[min(name_tokens, key=lambda c: (graph.nodes[c].line or 0,
                                                       graph.nodes[c].column or 0))].label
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
