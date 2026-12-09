"""How many times each loop can run, as a function of the input size n (T3.2).

A loop's bound comes from what it iterates over (``for``) or from how its
counter changes (``while``). Sizes are traced through the data flow of the
program graph: a value is of size n when it comes from a parameter or from
``input()`` (as in CodeComplex, values read from the input count as n), of
constant size when it comes only from literals, and unknown otherwise.

The rules, each giving "unknown" when it does not apply cleanly:

- ``for x in xs`` and comprehension clauses: the size of the iterable;
  ``range(a, b, step)`` runs as many times as ``a`` or ``b`` is large.
- ``while x > c`` (or ``x >= c``, ``x != c``, ``while x``) where every
  change to ``x`` in the loop is ``x //= k`` or ``x >>= k``: log n; where
  every change is ``x -= k``: as large as ``x`` starts.
- ``while i < limit`` (and ``<=``, ``!=``, either way round) where every
  change to ``i`` is ``i += k``: as large as the limit; ``i *= k`` or
  ``i <<= k``: log n.
- ``while lo <= hi`` (or ``<``) where every change to ``lo`` and ``hi``
  comes from a midpoint ``mid = (lo + hi) // 2``: log n (binary search).

Anything else, such as ``while q:`` work lists, ``while True``, a counter
reset inside the loop, or a counter that never changes, is unknown.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field

from .graphs import ProgramGraph, split_functions
from .loops import Loop

# --------------------------------------------------------------------------
# Bounds and sizes
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Bound:
    """How many times a loop can run.

    ``kind`` is "poly" (n to the power ``degree``; degree 0 is a constant),
    "log" (log n), "exp" (2 to the power n) or "unknown". ``reason`` says
    why, for explanations.
    """

    kind: str
    degree: int = 0
    reason: str = ""

    def __str__(self) -> str:
        if self.kind == "log":
            return "O(log n)"
        if self.kind == "unknown":
            return "unknown"
        if self.kind == "exp":
            return "O(2^n)"
        if self.degree == 0:
            return "O(1)"
        return "O(n)" if self.degree == 1 else f"O(n^{self.degree})"


def constant(reason: str) -> Bound:
    return Bound("poly", 0, reason)


def unknown(reason: str) -> Bound:
    return Bound("unknown", 0, reason)


# A size is the degree of n an expression's value can grow with (0 for a
# constant), or None when it cannot be told. EXP or more means it grows
# exponentially, e.g. 1 << n.
Size = int | None
EXP = 1000



@dataclass(frozen=True)
class Environment:
    """What one function can see of the rest of its file.

    ``returns``: size of the value each of the file's own functions returns
    (by name); ``globals``: size of each name assigned in the file's
    top-level code. A name read but not assigned in the function is looked
    up in ``globals``; anything not there stays unknown.
    """

    returns: Mapping[str, Size] = field(default_factory=dict)
    globals: Mapping[str, Size] = field(default_factory=dict)


NO_ENVIRONMENT = Environment()

INPUT_CALLS = {"input", "raw_input", "readline", "read", "readlines"}
READS_INPUT = re.compile(r"\b(input|raw_input|readline|readlines|stdin)\b")
SIZE_PRESERVING_CALLS = {
    "len", "int", "float", "str", "abs", "list", "tuple", "set", "frozenset", "sorted",
    "reversed", "enumerate", "zip", "map", "filter", "sum", "max", "min", "dict", "bytes",
    "bytearray", "iter", "next", "round", "ord", "bin", "hex", "oct", "deque", "Counter",
    "defaultdict", "OrderedDict", "array",
}
SIZE_PRESERVING_METHODS = {
    "split", "strip", "rstrip", "lstrip", "items", "keys", "values", "copy", "lower", "upper",
    "replace", "readline", "readlines", "read", "decode", "encode", "count", "index", "find",
    "pop", "popleft", "get",
}
SQRT_CALLS = {"sqrt", "isqrt"}
MUTATORS = {"append", "extend", "insert", "add", "appendleft", "extendleft", "update",
            "setdefault", "push", "heappush"}
CONTAINER_CALLS = {"list", "dict", "set", "deque", "defaultdict", "Counter", "OrderedDict",
                   "array", "bytearray"}
LITERAL_KEYWORDS = {"True", "False", "None"}
PUNCTUATION = {"(", ")", "[", "]", "{", "}", ",", ":", ".", "=", ";"}
NUMBER = re.compile(r"^(0[xob])?[0-9][0-9_]*(\.[0-9_]*)?([eE][+-]?[0-9]+)?[jJ]?$")
NAME = re.compile(r"^[A-Za-z_][A-Za-z_0-9]*$")
STRING = re.compile(r"""^[rRbBuUfF]{0,2}('|")""")


def _max(*sizes: Size) -> Size:
    known = [s for s in sizes if s is not None]
    if len(known) != len(sizes):
        return None
    return max(known, default=0)


class _Graph:
    """Navigation helpers over one function's program graph."""

    def __init__(self, graph: ProgramGraph):
        self.g = graph
        self.parent: dict[int, int] = {}
        self.children: dict[int, list[int]] = {}
        for e in graph.edges_of("child"):
            self.parent[e.target] = e.source
            self.children.setdefault(e.source, []).append(e.target)
        for kids in self.children.values():
            kids.sort(key=self.position)
        self.writes_into: dict[int, list[int]] = {}
        for e in graph.edges_of("last_may_write"):
            self.writes_into.setdefault(e.target, []).append(e.source)

    def position(self, node_id: int) -> tuple[int, int]:
        n = self.g.nodes[node_id]
        return (n.line or 0, n.column or 0)

    def label(self, node_id: int) -> str:
        return self.g.nodes[node_id].label

    def is_token(self, node_id: int) -> bool:
        return self.g.nodes[node_id].kind == "token"

    def kids(self, node_id: int) -> list[int]:
        """Children, in source order, without punctuation tokens."""
        return [c for c in self.children.get(node_id, [])
                if not (self.is_token(c) and self.label(c) in PUNCTUATION)]

    def tokens(self, node_id: int) -> list[int]:
        if self.is_token(node_id):
            return [node_id]
        out = []
        for c in self.children.get(node_id, []):
            out += self.tokens(c)
        return out

    def ancestors(self, node_id: int):
        p = self.parent.get(node_id)
        while p is not None:
            yield p
            p = self.parent.get(p)

    def text(self, node_id: int) -> str:
        return " ".join(self.label(t) for t in self.tokens(node_id))

    def is_parameter(self, token: int) -> bool:
        for a in self.ancestors(token):
            label = self.label(a)
            if label in ("parameters", "lambda_parameters"):
                return True
            if label in ("function_definition", "lambda", "block"):
                return False
        return False


# --------------------------------------------------------------------------
# Sizes of expressions
# --------------------------------------------------------------------------


def input_functions(source: str) -> frozenset[str]:
    """Names of the functions in a file that read input (e.g. ``def ii(): return
    int(input())``). Calls to them count as reading the input, like ``input()``."""
    return frozenset(fn.name.split(".")[-1] for fn in split_functions(source)
                     if READS_INPUT.search(fn.source))


class _Sizes:
    def __init__(self, nav: _Graph, input_funcs: frozenset[str] = frozenset(),
                 loops: list[Loop] | None = None, env: Environment = NO_ENVIRONMENT):
        self.input_funcs = input_funcs
        self.env = env
        self.statement_loops = [lp for lp in (loops or []) if lp.kind in ("for", "while")]
        self.nav = nav
        self.cache: dict[int, Size] = {}
        self.active: set[int] = set()

    # value sizes -----------------------------------------------------------

    def of(self, node: int) -> Size:
        """Degree of n that the value of an expression can grow with."""
        nav = self.nav
        label = nav.label(node)
        if nav.is_token(node):
            if NUMBER.match(label) or STRING.match(label) or label in LITERAL_KEYWORDS:
                return 0
            if NAME.match(label):
                return self.of_name(node)
            return None
        kids = nav.kids(node)
        if label in ("string", "concatenated_string", "list", "tuple", "set", "dictionary"):
            return 0  # a literal written in the code has a constant size
        if label in ("parenthesized_expression", "expression_statement") and len(kids) == 1:
            return self.of(kids[0])
        if label == "unary_operator":
            return self.of(kids[-1])
        if label == "not_operator" or label == "comparison_operator" or label == "boolean_operator":
            return 0
        if label == "binary_operator" and len(kids) == 3:
            left, op, right = kids
            return self.binary(self.of(left), nav.label(op), right)
        if label == "assignment" and kids:  # chained: a = b = 0
            return self.of(kids[-1])
        if label == "conditional_expression":
            return _max(*(self.of(k) for k in kids))
        if label == "call":
            return self.call(node, kids)
        if label == "attribute":
            return self.of(kids[0]) if kids else None
        if label == "subscript":
            base = self.of(kids[0]) if kids else None
            index = kids[1] if len(kids) > 1 else None
            if index is not None and nav.label(index) == "slice":
                return base  # a slice is as large as what it slices
            return None if base is None else min(base, 1)  # an element read from the input is n
        if label in ("list_comprehension", "set_comprehension", "generator_expression",
                     "dictionary_comprehension"):
            return self.comprehension_length(node)
        return None

    def binary(self, left: Size, op: str, right_node: int) -> Size:
        right = self.of(right_node)
        if op in ("+", "-", "|", "^", "&"):
            if op == "&" and (left == 0 or right == 0):
                return 0
            return _max(left, right)
        if op == "*":
            return None if left is None or right is None else min(left + right, EXP)
        if op in ("//", "/", ">>"):
            return left if right == 0 else None
        if op == "%":
            return right  # x % m is smaller than m
        if op == "**":
            exponent = self.nav.label(right_node)
            if left is not None and NUMBER.match(exponent) and "." not in exponent:
                return min(left * int(exponent.replace("_", ""), 0), EXP)
            if left == 0 and right is not None and right >= 1:
                return EXP  # 2 ** n
            return None  # n ** 0.5 and the like
        if op == "<<":
            if left == 0 and right is not None and right >= 1:
                return EXP  # 1 << n
            return left if right == 0 else None
        return None

    def call(self, node: int, kids: list[int]) -> Size:
        nav = self.nav
        func, args = kids[0], (kids[1] if len(kids) > 1 else None)
        arg_nodes = nav.kids(args) if args is not None else []
        arg_nodes = [a for a in arg_nodes if nav.label(a) != "keyword_argument"]
        if nav.is_token(func):
            name = nav.label(func)
            receiver = None
            alias = self.resolve_alias(func)
            if alias == "<input>":
                return 1
            if alias is not None:
                name = alias
        elif nav.label(func) == "attribute":
            parts = nav.kids(func)
            name, receiver = nav.label(parts[-1]), parts[0]
        else:
            return None
        if name in INPUT_CALLS or name in self.input_funcs:
            return 1
        if receiver is None and name in self.env.returns:
            return self.env.returns[name]
        if name in SQRT_CALLS:
            return None
        if name == "range":
            return self.range_length(arg_nodes)
        if receiver is not None and name in SIZE_PRESERVING_METHODS:
            return self.of(receiver)
        if receiver is None and name in SIZE_PRESERVING_CALLS:
            if name == "map" or name == "filter":
                arg_nodes = arg_nodes[1:]  # skip the function
            return _max(*(self.of(a) for a in arg_nodes)) if arg_nodes else 0
        return None

    def resolve_alias(self, func: int, depth: int = 0) -> str | None:
        """For a called name assigned in this function (``ti = input``,
        ``ma = map``, ``I = lambda: map(int, input().split())``), the name it
        stands for, or "<input>" if it reads the input."""
        nav = self.nav
        if depth > 5:
            return None
        for write in nav.writes_into.get(func, []):
            stmt = nav.parent.get(write)
            if stmt is None or nav.label(stmt) != "assignment":
                continue
            value = _strip_parens(nav, nav.kids(stmt)[-1])
            if nav.label(value) == "lambda":
                names = {nav.label(t) for t in nav.tokens(value)}
                if names & (INPUT_CALLS | self.input_funcs):
                    return "<input>"
                continue
            if nav.is_token(value) and NAME.match(nav.label(value)):
                name = nav.label(value)
                if name in INPUT_CALLS or name in self.input_funcs:
                    return "<input>"
                return self.resolve_alias(value, depth + 1) or name
            if nav.label(value) == "attribute":
                name = nav.label(nav.kids(value)[-1])
                return "<input>" if name in INPUT_CALLS else name
        return None

    def range_length(self, args: list[int]) -> Size:
        if not args or len(args) > 3:
            return None
        start_stop = args[:2]
        if len(args) == 3 and self.of(args[2]) != 0:
            return None  # a step that grows with n
        return _max(*(self.of(a) for a in start_stop))

    def comprehension_length(self, node: int) -> Size:
        nav = self.nav
        total = 0
        for clause in nav.kids(node):
            if nav.label(clause) == "for_in_clause":
                size = self.iterable_length(_clause_iterable(nav, clause))
                if size is None:
                    return None
                total += size
        return total

    # names -----------------------------------------------------------------

    def of_name(self, token: int) -> Size:
        if token in self.cache:
            return self.cache[token]
        if token in self.active:
            return 0  # a value defined from itself in a cycle adds nothing new
        self.active.add(token)
        nav = self.nav
        writes = nav.writes_into.get(token, [])
        if nav.is_parameter(token):
            size: Size = 1
        elif not writes:
            # a write with nothing before it (e.g. a loop target) has its own value;
            # a read with no definition is a global: known only if the file's
            # top-level code assigns it (imports and builtins stay unknown)
            if _is_write(nav, token):
                size = self.definition(token)
            else:
                size = self.env.globals.get(nav.label(token))
        else:
            size = _max(*(self.definition(w) for w in writes)) if writes else None
        self.active.discard(token)
        self.cache[token] = size
        return size

    def definition(self, write: int) -> Size:
        """Size of the value written to a name at this token."""
        key = -write - 1  # separate cache keys from of_name's
        if key in self.cache:
            return self.cache[key]
        if key in self.active:
            return 0  # x += 1 in a loop: the cycle adds nothing new
        self.active.add(key)
        size = self._definition(write)
        self.active.discard(key)
        self.cache[key] = size
        return size

    def _definition(self, write: int) -> Size:
        nav = self.nav
        if nav.is_parameter(write):
            return 1
        parent = nav.parent.get(write)
        if parent is None:
            return None
        if nav.label(parent) in ("subscript", "attribute"):
            # d[k] = v or obj.x = v changes the container, not what the name holds;
            # growth of the container is counted where it is created
            return 0
        # walk up through tuple/list patterns to the statement
        path = [write]
        node = parent
        while nav.label(node) in ("pattern_list", "tuple_pattern", "list_pattern",
                                  "parenthesized_expression"):
            path.append(node)
            node = nav.parent.get(node)
            if node is None:
                return None
        label = nav.label(node)
        kids = nav.kids(node)
        if label == "assignment" and len(kids) >= 2:
            target, value = kids[0], kids[-1]
            if nav.label(value) == "type":
                return None
            if target == write:
                size = self.of(value)
                if size == 0 and self.is_container(value):
                    return self.growth(nav.label(write))
                return size
            if target in path and nav.label(value) in ("expression_list", "tuple", "list"):
                names = [t for t in nav.tokens(target) if NAME.match(nav.label(t))]
                values = nav.kids(value)
                if write in names and len(values) == len(names):
                    return self.of(values[names.index(write)])
            if target in path:
                return self.of(value)  # n, m = map(int, input().split())
            return None
        if label == "augmented_assignment" and len(kids) == 3:
            target, op, value = kids
            previous = _max(*(self.definition(w) for w in nav.writes_into.get(write, [])
                              if w != write)) if nav.writes_into.get(write) else 0
            op_text = nav.label(op)[:-1]
            depth = self.loop_depth(write)
            if op_text in ("*", "<<", "**"):
                if depth:
                    return None  # repeated multiplication can grow exponentially
                v = self.of(value)
                return None if previous is None or v is None else min(previous + v, EXP)
            if op_text in ("//", "/", ">>", "%", "&"):
                return previous
            grown = _max(previous, self.of(value))
            if depth and grown is not None:
                # s += t in a loop grows with the number of iterations
                return max(grown, 1) if depth == 1 else None
            return grown
        if label in ("for_statement", "for_in_clause"):
            iterable = _for_iterable(nav, node) if label == "for_statement" else (
                _clause_iterable(nav, node))
            if iterable is None:
                return None
            if _is_range(nav, iterable):
                return self.iterable_length(iterable)
            length = self.iterable_length(iterable)
            return None if length is None else min(length, 1)
        if label == "named_expression":
            return self.of(kids[-1])
        return None

    # containers and accumulators ---------------------------------------------

    def loop_depth(self, token: int) -> int:
        """How many for/while loops of the function run the statement holding token."""
        ancestors = set(self.nav.ancestors(token))
        return sum(1 for lp in self.statement_loops if lp.body & ancestors)

    def growing_loop_depth(self, token: int) -> int:
        """Like loop_depth, but a for loop over something of constant size
        (``for i in range(1, 12)``) does not count."""
        ancestors = set(self.nav.ancestors(token))
        depth = 0
        for lp in self.statement_loops:
            if not lp.body & ancestors:
                continue
            if lp.kind == "for":
                iterable = _for_iterable(self.nav, lp.header)
                if iterable is not None and self.iterable_length(iterable) == 0:
                    continue
            depth += 1
        return depth

    def is_container(self, node: int) -> bool:
        nav = self.nav
        node = _strip_parens(nav, node)
        label = nav.label(node)
        if label in ("list", "dictionary", "set"):
            return True
        if label == "call":
            func = nav.kids(node)[0]
            return nav.is_token(func) and nav.label(func) in CONTAINER_CALLS
        if label == "binary_operator":  # [0] * 5
            return any(self.is_container(k) for k in nav.kids(node))
        return False

    def growth(self, name: str) -> Size:
        """Size of a container that starts small: how deep in loops it grows."""
        nav = self.nav
        depth = 0
        for node in nav.g.nodes.values():
            if node.kind != "token" or node.label != name:
                continue
            parent = nav.parent.get(node.id)
            if parent is None:
                continue
            grows = False
            if nav.label(parent) == "attribute":  # name.append(...)
                parts = nav.kids(parent)
                call = nav.parent.get(parent)
                grows = (parts and parts[0] == node.id and nav.label(parts[-1]) in MUTATORS
                         and call is not None and nav.label(call) == "call")
            elif nav.label(parent) == "augmented_assignment":
                grows = nav.kids(parent)[0] == node.id
            elif nav.label(parent) == "subscript":  # d[k] = v
                stmt = nav.parent.get(parent)
                grows = (stmt is not None and nav.label(stmt) == "assignment"
                         and nav.kids(stmt)[0] == parent)
            elif nav.label(parent) == "argument_list":  # heappush(name, x)
                call = nav.parent.get(parent)
                func = nav.kids(call)[0] if call is not None else None
                grows = (func is not None and nav.is_token(func) and nav.label(func) in MUTATORS
                         and nav.kids(parent)[:1] == [node.id])
            if grows:
                depth = max(depth, self.growing_loop_depth(node.id))
        return {0: 0, 1: 1}.get(depth)

    # iteration counts --------------------------------------------------------

    def iterable_length(self, node: int | None) -> Size:
        """Degree of n of the number of items an iterable yields."""
        if node is None:
            return None
        nav = self.nav
        label = nav.label(node)
        if label in ("string", "concatenated_string", "list", "tuple", "set", "dictionary"):
            return 0
        if nav.is_token(node) and STRING.match(label):
            return 0
        return self.of(node)


def _for_iterable(nav: _Graph, for_node: int) -> int | None:
    kids = nav.children.get(for_node, [])
    for i, k in enumerate(kids):
        if nav.is_token(k) and nav.label(k) == "in" and i + 1 < len(kids):
            return kids[i + 1]
    return None


def _clause_iterable(nav: _Graph, clause: int) -> int | None:
    return _for_iterable(nav, clause)


def _is_range(nav: _Graph, node: int) -> bool:
    if nav.label(node) != "call":
        return False
    func = nav.kids(node)[0]
    return nav.is_token(func) and nav.label(func) == "range"


# --------------------------------------------------------------------------
# Loop bounds
# --------------------------------------------------------------------------


def loop_bounds(graph: ProgramGraph, loops: list[Loop],
                input_funcs: frozenset[str] = frozenset(),
                env: Environment = NO_ENVIRONMENT) -> dict[int, Bound]:
    """Bound of every loop, keyed by the loop's header node id.

    ``input_funcs`` names functions of the same file that read input (see
    :func:`input_functions`); ``env`` gives the sizes of the file's globals
    and of what its functions return.
    """
    nav = _Graph(graph)
    sizes = _Sizes(nav, input_funcs, loops, env)
    return {loop.header: _bound(nav, sizes, loop) for loop in loops}


def _from_size(size: Size, what: str) -> Bound:
    if size is None:
        return unknown(f"cannot tell how large {what} is")
    if size == 0:
        return constant(f"{what} has a constant size")
    if size >= EXP:
        return Bound("exp", 0, f"{what} grows exponentially with the input")
    return Bound("poly", size, f"{what} grows with the input")


def _bound(nav: _Graph, sizes: _Sizes, loop: Loop) -> Bound:
    if loop.kind in ("for", "comprehension"):
        iterable = _for_iterable(nav, loop.header)
        if iterable is None:
            return unknown("no iterable found")
        return _from_size(sizes.iterable_length(iterable), f"`{nav.text(iterable)}`")
    if loop.kind == "while":
        return _while_bound(nav, sizes, loop)
    return unknown(f"{loop.kind} loop")


# while loops -------------------------------------------------------------


def _while_condition(nav: _Graph, header: int) -> int | None:
    kids = nav.kids(header)
    return kids[1] if len(kids) > 1 and nav.label(kids[0]) == "while" else None


def _names_in(nav: _Graph, node: int) -> list[int]:
    return [t for t in nav.tokens(node) if NAME.match(nav.label(t))
            and nav.label(t) not in LITERAL_KEYWORDS]


def _writes_in_loop(nav: _Graph, loop: Loop, name: str) -> list[int]:
    """Tokens inside the loop body (not the header) that assign to `name`."""
    writes = []
    for stmt in loop.body:
        if stmt == loop.header:
            continue
        for t in _statement_tokens(nav, stmt):
            if nav.label(t) == name and _is_write(nav, t):
                writes.append(t)
    return writes


def _statement_tokens(nav: _Graph, stmt: int) -> list[int]:
    """Tokens of a statement, not descending into nested blocks (they are statements too)."""
    out = []
    stack = [stmt]
    while stack:
        node = stack.pop()
        if nav.is_token(node):
            out.append(node)
            continue
        for c in nav.children.get(node, []):
            if nav.label(c) != "block":
                stack.append(c)
    return out


def _is_write(nav: _Graph, token: int) -> bool:
    node, child = nav.parent.get(token), token
    while node is not None and nav.label(node) in ("pattern_list", "tuple_pattern",
                                                    "list_pattern"):
        node, child = nav.parent.get(node), node
    if node is None:
        return False
    label = nav.label(node)
    kids = nav.kids(node)
    if label in ("assignment", "augmented_assignment") and kids and kids[0] == child:
        return True
    if label in ("for_statement", "for_in_clause"):
        return nav.kids(node)[1:2] == [child] if nav.kids(node) else False
    return False


def _update(nav: _Graph, write: int, midpoints: set[str]) -> str:
    """How an assignment changes a counter: halve, double, dec, inc, mid or other."""
    node = nav.parent.get(write)
    label = nav.label(node)
    kids = nav.kids(node)
    name = nav.label(write)
    if label == "augmented_assignment" and len(kids) == 3:
        op, value = nav.label(kids[1]), kids[2]
        const = _is_constant_expr(nav, value)
        if op in ("//=", ">>=", "/=") and const:
            return "halve"
        if op in ("*=", "<<=") and const:
            return "double"
        if op == "-=" and const:
            return "dec"
        if op == "+=" and const:
            return "inc"
        return "other"
    if label == "assignment" and len(kids) >= 2 and kids[0] == write:
        value = _strip_parens(nav, kids[-1])
        if nav.label(value) == "binary_operator":
            left, op, right = nav.kids(value)
            left, op_text = _strip_parens(nav, left), nav.label(op)
            if nav.is_token(left) and nav.label(left) == name and _is_constant_expr(nav, right):
                return {"//": "halve", ">>": "halve", "/": "halve", "*": "double",
                        "<<": "double", "-": "dec", "+": "inc"}.get(op_text, "other")
            if nav.is_token(left) and nav.label(left) in midpoints and op_text in "+-":
                return "mid"
        if nav.is_token(value) and nav.label(value) in midpoints:
            return "mid"
    return "other"


def _strip_parens(nav: _Graph, node: int) -> int:
    while nav.label(node) == "parenthesized_expression" and len(nav.kids(node)) == 1:
        node = nav.kids(node)[0]
    return node


def _is_constant_expr(nav: _Graph, node: int) -> bool:
    toks = [nav.label(t) for t in nav.tokens(node)]
    return all(NUMBER.match(t) or t in "+-*()" for t in toks) and any(NUMBER.match(t) for t in toks)


def _midpoint_names(nav: _Graph, loop: Loop) -> set[str]:
    """Names assigned (a + b) // 2 or (a + b) >> 1 inside the loop."""
    names = set()
    for stmt in loop.body:
        for t in _statement_tokens(nav, stmt):
            if not _is_write(nav, t):
                continue
            node = nav.parent.get(t)
            if nav.label(node) != "assignment":
                continue
            value = _strip_parens(nav, nav.kids(node)[-1])
            if nav.label(value) == "binary_operator":
                left, op, right = nav.kids(value)
                if nav.label(op) in ("//", ">>") and _is_constant_expr(nav, right):
                    names.add(nav.label(t))
    return names


def _initial_size(nav: _Graph, sizes: _Sizes, loop: Loop, token: int) -> Size:
    """Size of a counter as the loop starts: writes reaching the header from outside."""
    outside = [w for w in nav.writes_into.get(token, [])
               if not any(a in loop.body for a in nav.ancestors(w))]
    if nav.is_parameter(token) or any(nav.is_parameter(w) for w in outside):
        return 1
    if not outside:
        return None
    return _max(*(sizes.definition(w) for w in outside))


COMPARE_FLIP = {"<": ">", "<=": ">=", ">": "<", ">=": "<=", "!=": "!=", "==": "=="}


def _while_bound(nav: _Graph, sizes: _Sizes, loop: Loop) -> Bound:
    cond = _while_condition(nav, loop.header)
    if cond is None:
        return unknown("no loop condition found")
    return _condition_bound(nav, sizes, loop, _strip_parens(nav, cond))


def _rank(b: Bound) -> tuple[int, int]:
    """Order bounds by growth: constant < log n < n < n^2 < ... < 2^n."""
    if b.kind == "exp":
        return (EXP, 0)
    if b.kind == "log":
        return (0, 1)
    return (b.degree, 0) if b.degree == 0 else (b.degree, 2)


def _larger(a: Bound, b: Bound) -> Bound:
    return a if _rank(a) >= _rank(b) else b


def _condition_bound(nav: _Graph, sizes: _Sizes, loop: Loop, cond: int) -> Bound:
    # while A and B: the loop stops as soon as either fails, so if both are
    # bounded, the larger bound holds for the loop
    if nav.label(cond) == "boolean_operator":
        kids = nav.kids(cond)
        if len(kids) == 3 and nav.label(kids[1]) == "and":
            parts = [_condition_bound(nav, sizes, loop, _strip_parens(nav, k))
                     for k in (kids[0], kids[2])]
            if any(b.kind == "unknown" for b in parts):
                return unknown(f"a part of `{nav.text(cond)}` has no known bound")
            bound = _larger(*parts)
            return Bound(bound.kind, bound.degree, " and ".join(b.reason for b in parts))
    midpoints = _midpoint_names(nav, loop)

    def updates(name: str) -> set[str]:
        return {_update(nav, w, midpoints) for w in _writes_in_loop(nav, loop, name)}

    def describe(kind: str, size: Size, why: str) -> Bound:
        if size is None:
            return unknown(f"cannot tell how large the counter starts ({why})")
        if size == 0:
            return constant(f"{why}, starting from a constant")
        if kind == "log":
            return Bound("poly", 1, why) if size >= EXP else Bound("log", 0, why)
        return Bound("exp", 0, why) if size >= EXP else Bound("poly", size, why)

    label = nav.label(cond)
    # while x:  (truthiness of a counter)
    if nav.is_token(cond) and NAME.match(nav.label(cond)):
        name = nav.label(cond)
        ups = updates(name)
        if ups == {"halve"}:
            return describe("log", _initial_size(nav, sizes, loop, cond), f"`{name}` halves")
        if ups == {"dec"}:
            size = _initial_size(nav, sizes, loop, cond)
            return describe("poly", size, f"`{name}` counts down")
        return unknown(f"`while {name}` without a halving or decreasing counter")
    if label != "comparison_operator":
        return unknown(f"condition `{nav.text(cond)}` is not a simple comparison")
    kids = nav.kids(cond)
    if len(kids) != 3:
        return unknown(f"condition `{nav.text(cond)}` is not a simple comparison")
    left, op, right = _strip_parens(nav, kids[0]), nav.label(kids[1]), _strip_parens(nav, kids[2])
    if op not in COMPARE_FLIP or op == "==":
        return unknown(f"condition uses `{op}`")

    left_name = nav.label(left) if nav.is_token(left) and NAME.match(nav.label(left)) else None
    right_name = nav.label(right) if nav.is_token(right) and NAME.match(nav.label(right)) else None

    # binary search: while lo <= hi with midpoint updates
    if left_name and right_name and op in ("<", "<=", "!=", ">", ">="):
        ul, ur = updates(left_name), updates(right_name)
        if ul | ur and (ul | ur) <= {"mid"}:
            size = _max(_initial_size(nav, sizes, loop, left),
                        _initial_size(nav, sizes, loop, right))
            return describe("log", size, f"`{left_name}`..`{right_name}` halve around a midpoint")

    # put the changing counter on the left
    sides = [(left, left_name, op, right), (right, right_name, COMPARE_FLIP[op], left)]
    for counter, name, rel, limit in sides:
        if name is None:
            continue
        ups = updates(name)
        if not ups:
            continue
        limit_size = sizes.of(limit)
        limit_names = {nav.label(t) for t in _names_in(nav, limit)}
        if any(_writes_in_loop(nav, loop, n) for n in limit_names):
            return unknown(f"both `{name}` and the limit `{nav.text(limit)}` change in the loop")
        if ups == {"halve"} and rel in (">", ">=", "!="):
            return describe("log", _initial_size(nav, sizes, loop, counter), f"`{name}` halves")
        if ups == {"dec"} and rel in (">", ">=", "!="):
            start = _initial_size(nav, sizes, loop, counter)
            return describe("poly", _max(start, limit_size), f"`{name}` counts down")
        if ups == {"inc"} and rel in ("<", "<=", "!="):
            start = _initial_size(nav, sizes, loop, counter)
            return describe("poly", _max(start, limit_size),
                            f"`{name}` counts up to `{nav.text(limit)}`")
        if ups == {"double"} and rel in ("<", "<=", "!="):
            return describe("log", limit_size, f"`{name}` doubles up to `{nav.text(limit)}`")
        return unknown(f"`{name}` changes in a way the rules do not cover")
    return unknown(f"no counter in `{nav.text(cond)}` changes in the loop")


# --------------------------------------------------------------------------
# Costs of built-in calls (T3.4)
# --------------------------------------------------------------------------

# Calls that go once through their argument. min and max only when given a
# single argument: max(a, b) compares two values.
LINEAR_CALLS = {"sum", "min", "max", "any", "all"}
# Conversions copy their argument: list(xs), set(xs), ...
CONVERSION_CALLS = {"list", "tuple", "set", "frozenset", "dict", "deque", "Counter", "bytes",
                    "bytearray"}
SORTING_CALLS = {"sorted"}
# Methods whose cost does not depend on the receiver's type: every type that
# has them goes through the receiver (or, for join and extend, the argument).
LINEAR_METHODS = {"index", "count", "insert", "copy"}
LINEAR_ARGUMENT_METHODS = {"join", "extend"}
SORTING_METHODS = {"sort"}


@dataclass(frozen=True)
class CallCost:
    """The cost of one built-in call: linear in ``size`` (a degree of n, None
    if unknown), times log n when it sorts."""

    node: int
    line: int
    name: str
    loop: int | None  # header of the loop that runs the call on every iteration
    size: Size
    sorts: bool
    reason: str


def call_costs(graph: ProgramGraph, loops: list[Loop],
               input_funcs: frozenset[str] = frozenset(),
               env: Environment = NO_ENVIRONMENT) -> list[CallCost]:
    """The built-in calls of the function whose cost grows with the input.

    Calls of constant cost (``len(xs)``, ``max(a, b)``, ``sorted([3, 1, 2])``)
    are left out, and so are linear passes over input as it is read
    (``list(map(int, input().split()))``): n measures the whole input.
    Calls whose cost depends on the receiver's type, such as ``x in xs`` or
    ``xs.remove(x)`` (constant for a set, linear for a list), are not
    costed yet.
    """
    from .loops import _in_nested_scope, _root_function, _syntax_parents, loops_running

    nav = _Graph(graph)
    sizes = _Sizes(nav, input_funcs, loops, env)
    parents = _syntax_parents(graph)
    root = _root_function(graph, parents)

    found = []
    for node in graph.find("call", "syntax"):
        if _in_nested_scope(node.id, parents, root, graph):
            continue
        costed = _costed_call(nav, node.id)
        if costed is None or _unpacked(nav, node.id):
            continue
        name, data, sorts = costed
        if data is not None and not sorts and _reads_input(nav, sizes, data):
            continue  # converting a line as it is read: part of reading the input
        size = sizes.of(data) if data is not None else None
        if size == 0:
            continue
        what = f"`{nav.text(data)}`" if data is not None else "its argument"
        reason = (f"{name} goes through {what}, which "
                  + ("has an unknown size" if size is None else "grows with the input"))
        found.append((node, name, size, sorts, reason))

    placed = loops_running(graph, [node.id for node, *_ in found])
    return [CallCost(node.id, node.line or 0, name, placed[node.id], size, sorts, reason)
            for node, name, size, sorts, reason in found]


def _costed_call(nav: _Graph, call: int) -> tuple[str, int | None, bool] | None:
    """(name, the node the call goes through, whether it sorts) for a call in
    the cost table, else None."""
    kids = nav.kids(call)
    if not kids:
        return None
    func = kids[0]
    args_node = kids[1] if len(kids) > 1 else None
    if args_node is not None and nav.label(args_node) == "generator_expression":
        args = [args_node]  # sum(x for x in xs)
    elif args_node is not None:
        args = [a for a in nav.kids(args_node) if nav.label(a) != "keyword_argument"]
    else:
        args = []
    if nav.is_token(func):
        name = nav.label(func)
        if name in SORTING_CALLS and args:
            return name, args[0], True
        if name in LINEAR_CALLS and (len(args) == 1 or (name == "sum" and args)):
            return name, args[0], False
        if name in CONVERSION_CALLS and len(args) == 1:
            return name, args[0], False
        return None
    if nav.label(func) == "attribute":
        parts = nav.kids(func)
        name, receiver = nav.label(parts[-1]), parts[0]
        if name in SORTING_METHODS:
            return f".{name}", receiver, True
        if name in LINEAR_METHODS:
            return f".{name}", receiver, False
        if name in LINEAR_ARGUMENT_METHODS and args:
            return f".{name}", args[0], False
    return None


def _reads_input(nav: _Graph, sizes: _Sizes, node: int) -> bool:
    """True if the expression reads input itself (``map(int, input().split())``).

    Reading the input is not costed anywhere: n measures the whole input,
    so a linear pass over a line as it is read is part of reading it.
    Sorting what is read is still costed.
    """
    stack = [node]
    while stack:
        n = stack.pop()
        if nav.label(n) == "call":
            func = nav.kids(n)[0] if nav.kids(n) else None
            if func is not None and nav.is_token(func):
                name = nav.label(func)
                if (name in INPUT_CALLS or name in sizes.input_funcs
                        or sizes.resolve_alias(func) == "<input>"):
                    return True
            elif func is not None and nav.label(func) == "attribute":
                if nav.label(nav.kids(func)[-1]) in INPUT_CALLS:  # sys.stdin.readline()
                    return True
        stack.extend(nav.children.get(n, []))
    return False


def _unpacked(nav: _Graph, call: int) -> bool:
    """True if the call's result is unpacked into names (``a, b = list(...)``):
    then it holds as many items as there are names, a constant."""
    stmt = nav.parent.get(call)
    if stmt is None or nav.label(stmt) != "assignment":
        return False
    kids = nav.kids(stmt)
    return (len(kids) >= 2 and kids[-1] == call
            and nav.label(kids[0]) in ("pattern_list", "tuple_pattern", "list_pattern"))


# --------------------------------------------------------------------------
# Summaries passed between a file's functions
# --------------------------------------------------------------------------


def return_size(graph: ProgramGraph, input_funcs: frozenset[str] = frozenset(),
                env: Environment = NO_ENVIRONMENT) -> Size:
    """Size of the value the function returns: the largest of its return
    statements (0 if it returns nothing). Unknown for generators."""
    from .loops import _in_nested_scope, _root_function, _syntax_parents, find_loops

    nav = _Graph(graph)
    parents = _syntax_parents(graph)
    root = _root_function(graph, parents)
    sizes = _Sizes(nav, input_funcs, find_loops(graph), env)
    values = []
    for node in graph.nodes.values():
        if node.kind != "syntax" or node.label not in ("return_statement", "yield"):
            continue
        if _in_nested_scope(node.id, parents, root, graph):
            continue
        if node.label == "yield":
            return None
        kids = nav.kids(node.id)
        values.append(sizes.of(kids[1]) if len(kids) > 1 else 0)
    return _max(*values)


def global_sizes(graph: ProgramGraph, input_funcs: frozenset[str] = frozenset(),
                 env: Environment = NO_ENVIRONMENT) -> dict[str, Size]:
    """Size of each name the function assigns: the largest of its
    assignments. Used on a file's wrapped top-level code, whose names are
    the globals its functions read."""
    from .loops import find_loops

    nav = _Graph(graph)
    sizes = _Sizes(nav, input_funcs, find_loops(graph), env)
    found: dict[str, list[Size]] = {}
    for node in graph.nodes.values():
        if node.kind == "token" and NAME.match(node.label) and _is_write(nav, node.id):
            found.setdefault(node.label, []).append(sizes.definition(node.id))
    return {name: _max(*values) for name, values in found.items()}
