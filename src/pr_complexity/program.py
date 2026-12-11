"""Costs across a whole file: calls to the file's own functions.

Each function is estimated on its own graph, with its parameters taken as
size n (as everywhere else). A call ``f(...)`` then costs what ``f`` costs,
once per iteration of the loop that runs the call, like a built-in call.
Functions are estimated callee first; functions that call each other in a
cycle are reported as unknown, as direct recursion is (decision D2).

Calls by name (``f(...)``) and calls on ``self`` or ``cls`` (``self.m(...)``,
a method of the same class) are resolved to the one function of the file
with that name (nested functions and methods included). Calls on other
objects (``obj.m()``) and names defined more than once in the file are not
costed yet.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from .analysis import Estimate, analyse
from .bounds import (
    SELF_NAMES,
    Environment,
    Size,
    global_sizes,
    input_functions,
    return_size,
)
from .external import Patterns, external_calls, import_names, load_patterns
from .graphs import GraphBuildError, ProgramGraph, build_graph, split_functions, wrap_module
from .loops import _in_nested_scope, _root_function, _syntax_parents


@dataclass
class ProgramEstimate:
    """The estimate of a file's top-level code and of each of its functions.

    Line numbers in every estimate (loops, reasons) are the file's.
    """

    top_level: Estimate | None  # None if no graph could be built
    functions: dict[str, Estimate]  # by qualified name, e.g. "Solver.run"


def analyse_program(source: str, builtin_costs: bool = True,
                    patterns: Patterns | None = None) -> ProgramEstimate:
    """Estimate every function of a file, and its top-level code, costing
    calls between them.

    Sizes flow both ways between a function and the top-level code: a
    function reads globals the top level assigns, and the top level uses
    what functions return. To keep the order fixed, sizes are worked out in
    three passes: globals without return values, then return values (callee
    first) with those globals, then globals again with the return values.
    The estimates use the final globals and return values.

    Each estimate also lists the function's external calls (file, database,
    network, subprocess) and how many times each can run, including those
    made through the file's own functions (see external.py). ``patterns``
    defaults to the ones shipped with the tool.
    """
    patterns = patterns or load_patterns()
    imports = import_names(source)
    helpers = input_functions(source)
    functions = split_functions(source)
    short = Counter(fn.name.split(".")[-1] for fn in functions)
    by_name = {fn.name.split(".")[-1]: fn for fn in functions
               if short[fn.name.split(".")[-1]] == 1}

    graphs: dict[str, ProgramGraph | None] = {}

    def graph_of(name: str) -> ProgramGraph | None:
        if name not in graphs:
            try:
                graphs[name] = build_graph(by_name[name].source,
                                           first_line=by_name[name].start_line)
            except GraphBuildError:
                graphs[name] = None
        return graphs[name]

    try:
        module: ProgramGraph | None = build_graph(wrap_module(source), first_line=0)
    except GraphBuildError:
        module = None

    def callee_first(name, active, done, compute, cycle_value):
        """Compute ``name`` after the functions it calls; a cycle gets cycle_value."""
        if name in done:
            return done[name]
        graph = graph_of(name)
        active.append(name)
        if graph is not None:
            for callee in sorted(called_names(graph) & by_name.keys()):
                if callee == name or callee in done:
                    continue
                if callee in active:
                    done[callee] = cycle_value(active[active.index(callee):] + [callee])
                else:
                    callee_first(callee, active, done, compute, cycle_value)
        active.pop()
        if name not in done:  # not already set as part of a cycle
            done[name] = compute(name, graph)
        return done[name]

    # 1. globals, then what each function returns
    globals0 = global_sizes(module, helpers) if module is not None else {}
    returns: dict[str, Size] = {}

    def compute_return(name, graph):
        if graph is None:
            return None
        return return_size(graph, helpers, Environment(returns, globals0))

    for name in by_name:
        callee_first(name, [], returns, compute_return, lambda cycle: None)

    # 2. globals again, now with return values; then the estimates
    globals_ = (global_sizes(module, helpers, Environment(returns, {}))
                if module is not None else {})
    env = Environment(returns, globals_)
    done: dict[str, Estimate] = {}

    def compute_estimate(name, graph):
        if graph is None:
            return Estimate("unknown", "no program graph could be built")
        callees = {c: done[c] for c in called_names(graph) & by_name.keys()
                   if c != name and c in done}
        return with_external(graph, analyse(graph, helpers, builtin_costs, callees, env), callees)

    def with_external(graph, estimate, callees):
        estimate.external = external_calls(graph, estimate, patterns, imports, callees)
        return estimate

    def cycle_estimate(cycle):
        return Estimate("unknown", f"recursion through {' -> '.join(cycle)} (D2)")

    for name in by_name:
        callee_first(name, [], done, compute_estimate, cycle_estimate)

    functions_out = {}
    for fn in functions:
        key = fn.name.split(".")[-1]
        if short[key] == 1 and key in done:
            functions_out[fn.name] = done[key]
            continue
        try:  # duplicate names: analysed on their own
            graph = build_graph(fn.source, first_line=fn.start_line)
        except GraphBuildError:
            continue
        calls = {c: done[c] for c in called_names(graph) & done.keys()}
        functions_out[fn.name] = with_external(
            graph, analyse(graph, helpers, builtin_costs, calls, env), calls)

    if module is None:
        return ProgramEstimate(None, functions_out)
    calls = {c: done[c] for c in called_names(module) & done.keys()}
    top = with_external(module, analyse(module, helpers, builtin_costs, calls, env), calls)
    return ProgramEstimate(top, functions_out)


def called_names(graph: ProgramGraph) -> set[str]:
    """Names called directly (``f(...)``, ``self.f(...)``) by the function in
    ``graph``, outside nested functions and lambdas."""
    parents = _syntax_parents(graph)
    root = _root_function(graph, parents)
    children: dict[int, list[int]] = {}
    for child, parent in parents.items():
        children.setdefault(parent, []).append(child)
    names = set()
    for call in graph.find("call", "syntax"):
        if _in_nested_scope(call.id, parents, root, graph):
            continue
        name = called_name(graph, call.id, children)
        if name:
            names.add(name)
    return names


def called_name(graph: ProgramGraph, call: int, children: dict[int, list[int]]) -> str | None:
    """The name a call resolves to among the file's functions: ``f`` for
    ``f(...)``, and ``m`` for ``self.m(...)`` or ``cls.m(...)`` (a method of
    the same class). None for other calls."""
    def ordered(node):
        return sorted(children.get(node, []),
                      key=lambda c: (graph.nodes[c].line or 0, graph.nodes[c].column or 0))

    kids = ordered(call)
    if not kids:
        return None
    func = graph.nodes[kids[0]]
    if func.kind == "token":
        return func.label
    if func.label == "attribute":
        parts = ordered(func.id)
        if len(parts) == 3 and graph.nodes[parts[0]].kind == "token" \
                and graph.nodes[parts[0]].label in SELF_NAMES:
            return graph.nodes[parts[2]].label
    return None
