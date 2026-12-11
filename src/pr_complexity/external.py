"""How many times each external call can run (T4).

An external call leaves the process: a file, database, network or
subprocess call, matched against the patterns in ``external_calls.json``
(or a file of the same shape). Such a call takes far longer than an
ordinary operation, so how often it can run matters on its own: a change
can keep a function O(n) while turning one database query into n.

The count of a call is the product of the bounds of the loops that run it,
the same bounds used for complexity: once outside any loop, n times inside
one loop over n. A call inside a retry loop counts once. Calls reached
through the file's own functions are counted too: a helper that queries the
database once, called inside a loop over n, makes n queries. A call inside
a recursive function, or under a loop with no known bound, has an unknown
count.

Limits: method patterns match by name only, so a method called ``execute``
on something that is not a database is a false alarm; calls made by
imported code or by methods (``obj.m()``) are not followed.
"""

from __future__ import annotations

import ast
import json
import warnings
from collections.abc import Mapping
from dataclasses import dataclass
from importlib import resources
from pathlib import Path

from .analysis import (
    Cost,
    Estimate,
    _is_retry_loop,
    _own_calls,
    _recursive_call_line,
    cost_of,
)
from .bounds import _Graph
from .graphs import ProgramGraph
from .loops import _in_nested_scope, _root_function, _syntax_parents, loops_running

ONE = Cost()


@dataclass(frozen=True)
class Patterns:
    """category -> (full call names, method-name suffixes)."""

    calls: Mapping[str, str]  # full dotted name -> category
    methods: Mapping[str, str]  # dotted suffix -> category

    def match(self, dotted: str, has_receiver: bool) -> str | None:
        if dotted in self.calls:
            return self.calls[dotted]
        if has_receiver:
            parts = dotted.split(".")
            for i in range(len(parts) - 1, 0, -1):
                category = self.methods.get(".".join(parts[i:]))
                if category:
                    return category
        return None


def load_patterns(path: str | Path | None = None) -> Patterns:
    """The patterns in ``path``, or the ones shipped with the tool."""
    if path is None:
        text = resources.files("pr_complexity").joinpath("external_calls.json").read_text(
            encoding="utf-8")
    else:
        text = Path(path).read_text(encoding="utf-8")
    data = json.loads(text)
    calls, methods = {}, {}
    for category, entry in data.items():
        if category.startswith("_"):
            continue
        for name in entry.get("calls", []):
            calls[name] = category
        for name in entry.get("methods", []):
            methods[name] = category
    return Patterns(calls, methods)


@dataclass(frozen=True)
class ExternalCall:
    """One external call of a function, with how many times it can run."""

    label: str  # what is called, as written: "db.execute", "requests.get"
    category: str  # file, database, network or subprocess
    line: int  # where, in the function analysed (the call site, for a helper's call)
    count: Cost | None  # None when it cannot be bounded
    via: str | None = None  # the own function it is made in, when reached through a call

    @property
    def shown(self) -> str:
        return f"{self.label}() via {self.via}()" if self.via else f"{self.label}()"


def import_names(source: str) -> dict[str, str]:
    """Local name -> full dotted name, from the file's imports
    (``import requests as rq`` gives rq -> requests,
    ``from subprocess import run`` gives run -> subprocess.run)."""
    try:
        with warnings.catch_warnings():  # e.g. invalid escape sequences in old code
            warnings.simplefilter("ignore")
            tree = ast.parse(source)
    except (SyntaxError, ValueError):
        return {}
    names = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.asname:
                    names[alias.asname] = alias.name
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            for alias in node.names:
                names[alias.asname or alias.name] = f"{node.module}.{alias.name}"
    return names


def count_text(cost: Cost | None) -> str:
    """How many times, as text: 1, n, n^2, log n, n log n, 2^n or ?"""
    if cost is None:
        return "?"
    if cost.exponential:
        return "2^n"
    power = "" if cost.degree == 0 else "n" if cost.degree == 1 else f"n^{cost.degree}"
    logs = "" if cost.logs == 0 else "log n" if cost.logs == 1 else f"log^{cost.logs} n"
    return " ".join(p for p in (power, logs) if p) or "1"


def grows(cost: Cost | None) -> bool:
    return cost is not None and cost != ONE


def summarise(calls: list[ExternalCall]) -> dict[str, Cost | None]:
    """The largest count of each external call, by its shown name (unknown
    is the largest)."""
    out: dict[str, Cost | None] = {}
    for call in calls:
        key = call.shown
        if key in out and (out[key] is None or (call.count is not None
                                                 and call.count <= out[key])):
            continue
        out[key] = call.count
    return out


def external_calls(graph: ProgramGraph, estimate: Estimate, patterns: Patterns,
                   imports: Mapping[str, str] | None = None,
                   callees: Mapping[str, Estimate] | None = None,
                   ) -> list[ExternalCall]:
    """The external calls of the function in ``graph``, made directly or
    through the file's own functions (each callee's are in its
    ``Estimate.external``)."""
    nav = _Graph(graph)
    imports = imports or {}
    parents = _syntax_parents(graph)
    root = _root_function(graph, parents)
    loops = {lp.header: lp for lp in estimate.loops}
    retry = {h for h, lp in loops.items() if _is_retry_loop(graph, lp)}
    recursive = _recursive_call_line(graph) is not None

    def times(loop_header: int | None) -> Cost | None:
        """How many times code run by this loop (and the loops around it) runs."""
        if recursive:
            return None
        total = ONE
        while loop_header is not None:
            loop = loops.get(loop_header)
            if loop is None:
                return None
            if loop_header not in retry:
                bound = estimate.bounds.get(loop_header)
                cost = cost_of(bound) if bound is not None else None
                if cost is None:
                    return None
                total = total.times(cost)
            loop_header = loop.parent
        return total

    direct = []
    for call in graph.find("call", "syntax"):
        if _in_nested_scope(call.id, parents, root, graph):
            continue
        kids = nav.kids(call.id)
        if not kids:
            continue
        dotted, has_receiver = _dotted(nav, kids[0], imports)
        category = patterns.match(dotted, has_receiver) if dotted else None
        if category:
            label = _label(nav, kids[0])
            direct.append((call.id, call.line or 0, label, category))

    placed = loops_running(graph, [node for node, *_ in direct]) if direct else {}
    found = [ExternalCall(label, category, line, times(placed[node]))
             for node, line, label, category in direct]

    for _node, line, name, loop in _own_calls(graph, callees or {}):
        site = times(loop)
        for inner in callees[name].external:
            count = None if site is None or inner.count is None else site.times(inner.count)
            found.append(ExternalCall(inner.label, inner.category, line, count,
                                      inner.via or name))
    return sorted(found, key=lambda c: (c.line, c.label))


def _dotted(nav: _Graph, func: int, imports: Mapping[str, str]) -> tuple[str | None, bool]:
    """The called name with imports resolved (``rq.get`` -> ``requests.get``),
    and whether it is called on a receiver. Parts that are not names (a call,
    a subscript) become ``?``."""
    parts = []
    node = func
    while nav.label(node) == "attribute":
        kids = nav.kids(node)
        parts.append(nav.label(kids[-1]))
        node = kids[0]
    if nav.is_token(node):
        parts.append(nav.label(node))
    else:
        parts.append("?")
    parts.reverse()
    if parts[0] in imports:
        parts[0:1] = imports[parts[0]].split(".")
    return ".".join(parts), len(parts) > 1


def _label(nav: _Graph, func: int) -> str:
    return "".join(nav.text(func).split())
