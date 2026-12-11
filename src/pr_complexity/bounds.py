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

# self.m(...) and cls.m(...) call a method of the same class
SELF_NAMES = {"self", "cls"}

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


INPUT_ALIAS = re.compile(r"^\s*([A-Za-z_]\w*)\s*=\s*(lambda\b.*|[A-Za-z_][\w.]*)\s*(#.*)?$")


def input_functions(source: str) -> frozenset[str]:
    """Names in a file that read input when called: functions such as ``def
    ii(): return int(input())``, and names assigned a lambda or an alias that
    reads input (``I = lambda: map(int, input().split())``, ``rl =
    sys.stdin.readline``). Calls to them count as reading the input."""
    names = {fn.name.split(".")[-1] for fn in split_functions(source)
             if READS_INPUT.search(fn.source)}
    aliases = [m for line in source.splitlines() for part in line.split(";")
               if (m := INPUT_ALIAS.match(part))]
    while True:  # an alias of an alias (ii = lambda: int(rl())) reads input too
        known = re.compile(r"\b(" + "|".join(map(re.escape, names | {"input"})) + r")\b")
        found = {m.group(1) for m in aliases
                 if READS_INPUT.search(m.group(2)) or known.search(m.group(2))}
        if found <= names:
            return frozenset(names)
        names |= found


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
        if name in self.env.returns and (receiver is None or (
                nav.is_token(receiver) and nav.label(receiver) in SELF_NAMES)):
            return self.env.returns[name]  # f(...) or self.f(...): one of the file's functions
        if name in SQRT_CALLS:
            return None
        if name == "pow" and receiver is None and len(arg_nodes) == 3:
            return self.of(arg_nodes[2])  # pow(a, b, m) is smaller than m
        if name == "pow" and receiver is None and len(arg_nodes) == 2:
            return self.binary(self.of(arg_nodes[0]), "**", arg_nodes[1])
        if name == "range":
            return self.range_length(arg_nodes)
        if name in ("combinations", "permutations", "combinations_with_replacement"):
            return self.choices(arg_nodes, all_orders=name == "permutations")
        if name == "product":
            return self.product(args, arg_nodes)
        if receiver is not None and name in SIZE_PRESERVING_METHODS:
            return self.of(receiver)
        if receiver is None and name in SIZE_PRESERVING_CALLS:
            if name == "map" or name == "filter":
                arg_nodes = arg_nodes[1:]  # skip the function
            return _max(*(self.of(a) for a in arg_nodes)) if arg_nodes else 0
        return None

    def kind(self, node: int, depth: int = 0) -> str | None:
        """What kind of container an expression holds: "seq" (list, tuple,
        string: membership and removal go through it), "hash" (set, dict:
        constant time), "range", or None if it cannot be told."""
        nav = self.nav
        node = _strip_parens(nav, node)
        label = nav.label(node)
        if depth > 8:
            return None
        if label in ("list", "tuple", "string", "concatenated_string", "list_comprehension") \
                or (nav.is_token(node) and STRING.match(label)):
            return "seq"
        if label in ("set", "dictionary", "set_comprehension", "dictionary_comprehension"):
            return "hash"
        if label == "binary_operator" and len(nav.kids(node)) == 3:
            left, op, right = nav.kids(node)
            if nav.label(op) in ("+", "*"):
                kinds = {self.kind(left, depth + 1), self.kind(right, depth + 1)}
                return "seq" if "seq" in kinds else None
            return None
        if label == "subscript" and len(nav.kids(node)) == 2 \
                and nav.label(nav.kids(node)[1]) == "slice":
            return "seq"  # only lists, tuples and strings can be sliced
        if label == "call" and nav.kids(node):
            func = nav.kids(node)[0]
            if nav.is_token(func):
                name = nav.label(func)
                alias = self.resolve_alias(func)
                if alias == "<input>" or name in INPUT_CALLS:
                    return "seq"
                name = alias or name
                if name in SEQUENCE_CALLS:
                    return "seq"
                if name in HASHED_CALLS:
                    return "hash"
                if name == "range":
                    return "range"
                return None
            if nav.label(func) == "attribute":
                method = nav.label(nav.kids(func)[-1])
                if method in SEQUENCE_METHODS:
                    return "seq"
                if method in ("keys", "items"):
                    return "hash"
            return None
        if nav.is_token(node) and NAME.match(label):
            if nav.is_parameter(node):
                return _annotated_kind(nav, node)
            writes = self.proper_writes(node, nav.writes_into.get(node, []))
            kinds = set()
            for w in writes:
                if nav.is_parameter(w):
                    kinds.add(_annotated_kind(nav, w))
                    continue
                stmt = nav.parent.get(w)
                if stmt is None or nav.label(stmt) != "assignment" or nav.kids(stmt)[0] != w:
                    return None
                kinds.add(self.kind(nav.kids(stmt)[-1], depth + 1))
            return kinds.pop() if len(kinds) == 1 else None
        return None

    def choices(self, args: list[int], all_orders: bool) -> Size:
        """Number of items of combinations(xs, k) or permutations(xs, k):
        n^k for a constant k, exponential when k grows (or for permutations
        of all of xs)."""
        if not args:
            return None
        pool = self.of(args[0])
        if pool is None:
            return None
        if pool == 0:
            return 0
        if len(args) < 2:
            return EXP if all_orders else None
        k = args[1]
        if self.nav.is_token(k) and NUMBER.match(self.nav.label(k)) \
                and "." not in self.nav.label(k):
            return min(pool * int(self.nav.label(k).replace("_", ""), 0), EXP)
        return EXP if self.of(k) else None

    def product(self, args_node: int | None, args: list[int]) -> Size:
        """Number of items of product(a, b, ...) or product(xs, repeat=k)."""
        nav = self.nav
        repeat = 1
        for kw in (nav.kids(args_node) if args_node is not None else []):
            if nav.label(kw) == "keyword_argument":
                key, value = nav.kids(kw)[0], nav.kids(kw)[-1]
                if nav.label(key) != "repeat":
                    return None
                text = nav.label(value) if nav.is_token(value) else ""
                if NUMBER.match(text) and "." not in text:
                    repeat = int(text.replace("_", ""), 0)
                else:
                    return EXP if self.of(value) else None
        sizes = [self.of(a) for a in args]
        if not sizes or any(x is None for x in sizes):
            return None
        return min(sum(sizes) * repeat, EXP)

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
        # A step that grows with n only makes the range shorter: the span from
        # start to stop is still an upper bound (range steps are whole numbers).
        return _max(*(self.of(a) for a in args[:2]))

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
            size = _max(*(self.definition(w) for w in self.proper_writes(token, writes)))
        self.active.discard(token)
        self.cache[token] = size
        return size

    def proper_writes(self, token: int, writes: list[int]) -> list[int]:
        """The writes that give a name its value, leaving out item writes
        (``d[k] = v``, ``obj.x = v``): those change an item, not the name.
        If only item writes reach, fall back to the name's other assignments
        in the function (the graph does not link an item write to the
        definition before it)."""
        nav = self.nav
        proper = [w for w in writes if not _item_write(nav, w)]
        if proper:
            return proper
        name = nav.label(token)
        fallback = [n.id for n in nav.g.nodes.values()
                    if n.kind == "token" and n.label == name and _is_write(nav, n.id)
                    and not _item_write(nav, n.id)]
        return fallback or writes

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
            # d[k] = v or obj.x = v changes an item of what the name holds, not
            # the name: its size is what it held before (growth of a container
            # is counted where the container is created)
            before = [w for w in nav.writes_into.get(write, []) if w != write]
            if before:
                return _max(*(self.definition(w) for w in self.proper_writes(write, before)))
            return self.env.globals.get(nav.label(write))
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

    def items_added(self, token: int) -> Size:
        """How many times the statement holding token runs, as a degree of n:
        the sizes of the loops around it added up (a for loop over n items
        inside another adds 2). A while loop counts as n. Unknown if a for
        loop's iterable is."""
        ancestors = set(self.nav.ancestors(token))
        total = 0
        for lp in self.statement_loops:
            if not lp.body & ancestors:
                continue
            if lp.kind == "for":
                iterable = _for_iterable(self.nav, lp.header)
                size = self.iterable_length(iterable) if iterable is not None else None
                if size is None:
                    return None
                total += min(size, EXP)
            else:
                total += 1
        return min(total, EXP)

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
        """Size of a container that starts small: how many items the loops
        around its appends can add (n^2 for an append inside two loops over n)."""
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
                here = self.items_added(node.id)
                if here is None:
                    return None
                depth = max(depth, here)
        return depth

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
        harmonic = _harmonic_step(nav, sizes, loop, iterable)
        if harmonic is not None:
            return harmonic
        return _from_size(sizes.iterable_length(iterable), f"`{nav.text(iterable)}`")
    if loop.kind == "while":
        return _while_bound(nav, sizes, loop)
    return unknown(f"{loop.kind} loop")


def _harmonic_step(nav: _Graph, sizes: _Sizes, loop: Loop, iterable: int) -> Bound | None:
    """``for j in range(a, n, i)`` inside ``for i in range(1, ...)``: n/i
    iterations for each i, which add up to n/1 + n/2 + ... = n log n over the
    outer loop. Given as log n, so that multiplying by the outer loop's n
    gives n log n."""
    if loop.kind != "for" or not _is_range(nav, iterable):
        return None
    args = [a for a in nav.kids(nav.kids(iterable)[1]) if nav.label(a) != "keyword_argument"] \
        if len(nav.kids(iterable)) > 1 else []
    if len(args) != 3:
        return None
    step = _strip_parens(nav, args[2])
    if not (nav.is_token(step) and NAME.match(nav.label(step))):
        return None
    for outer in sizes.statement_loops:
        if outer.kind != "for" or outer.header == loop.header \
                or loop.header not in outer.body:
            continue
        kids = nav.kids(outer.header)
        target = kids[1] if len(kids) > 1 else None
        outer_iterable = _for_iterable(nav, outer.header)
        if target is None or not nav.is_token(target) or nav.label(target) != nav.label(step) \
                or outer_iterable is None or not _is_range(nav, outer_iterable):
            continue
        outer_args = nav.kids(nav.kids(outer_iterable)[1])
        start = nav.label(outer_args[0]) if len(outer_args) >= 2 and nav.is_token(outer_args[0]) \
            else ""
        if not (start.isdigit() and int(start) >= 1):
            return None  # a step that can be 0 or negative
        if _writes_in_loop(nav, outer, nav.label(step)) and any(
                w != target for w in _writes_in_loop(nav, outer, nav.label(step))):
            return None
        span = sizes.range_length(args)
        if span is None:
            return None
        if span == 0:
            return constant(f"`{nav.text(iterable)}` has a constant size")
        return Bound("log", 0, f"steps by `{nav.label(step)}`: n/{nav.label(step)} iterations, "
                               f"n log n over the loop on `{nav.label(step)}`")
    return None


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


POP_METHODS = {"pop", "popleft", "popitem"}
POP_CALLS = {"heappop"}


def _drained_container(nav: _Graph, loop: Loop, cond: int) -> int | None:
    """For ``while q:``, ``while len(q):`` or ``while len(q) > c:`` (also
    ``!= c``, ``>= c``, with c a constant or a value the loop does not
    change, and q a name or an entry such as ``q[k]``) where every iteration
    takes an item from q and nothing adds to it: the node of q."""
    cond = _strip_parens(nav, cond)
    target = None
    if _container_expr(nav, cond):
        target = cond
    elif nav.label(cond) in ("call", "comparison_operator"):
        call = cond if nav.label(cond) == "call" else _strip_parens(nav, nav.kids(cond)[0])
        if nav.label(cond) == "comparison_operator":
            kids = nav.kids(cond)
            if len(kids) != 3 or nav.label(kids[1]) not in (">", "!=", ">="):
                return None
            limit = kids[2]
            if not (_is_constant_expr(nav, limit) or _invariant(nav, loop, limit)):
                return None
        if nav.label(call) != "call":
            return None
        func, *rest = nav.kids(call)
        args = nav.kids(rest[0]) if rest else []
        if nav.label(func) == "len" and len(args) == 1 and _container_expr(nav, args[0]):
            target = args[0]
    if target is None:
        return None
    text = nav.text(target)
    names = {nav.label(t) for t in _names_in(nav, target)}
    if any(_writes_in_loop(nav, loop, n) for n in names) or _grown_in_loop(nav, loop, text):
        return None
    for stmt in loop.body:
        if stmt == loop.header:
            continue
        for node in _subtree(nav, stmt):
            if nav.label(node) != "call" or not nav.kids(node) \
                    or not _runs_every_iteration(nav, loop, node):
                continue
            func = nav.kids(node)[0]
            if nav.label(func) == "attribute":
                parts = nav.kids(func)
                if nav.text(parts[0]) == text and nav.label(parts[-1]) in POP_METHODS:
                    return target
            elif nav.is_token(func) and nav.label(func) in POP_CALLS:
                args = nav.kids(nav.kids(node)[1]) if len(nav.kids(node)) > 1 else []
                if args and nav.text(args[0]) == text:
                    return target
    return None


def _container_expr(nav: _Graph, node: int) -> bool:
    """A name, or an entry of one (``q``, ``q[k]``, ``self.q``)."""
    if nav.is_token(node):
        return NAME.match(nav.label(node)) is not None
    if nav.label(node) in ("subscript", "attribute"):
        return not any(nav.label(n) == "call" for n in _subtree(nav, node))
    return False


def _grown_in_loop(nav: _Graph, loop: Loop, text: str) -> bool:
    """True if the loop adds to the container written ``text``:
    ``text.append(...)``, ``heappush(text, ...)`` and the like."""
    for stmt in loop.body:
        if stmt == loop.header:
            continue
        for node in _subtree(nav, stmt):
            if nav.label(node) != "call" or not nav.kids(node):
                continue
            func = nav.kids(node)[0]
            if nav.label(func) == "attribute":
                parts = nav.kids(func)
                if nav.text(parts[0]) == text and nav.label(parts[-1]) in MUTATORS:
                    return True
            elif nav.is_token(func) and nav.label(func) in MUTATORS:
                args = nav.kids(nav.kids(node)[1]) if len(nav.kids(node)) > 1 else []
                if args and nav.text(args[0]) == text:
                    return True
    return False


FALSY = {"False", "0", "None", "''", '""'}


def _marking_bound(nav: _Graph, sizes: _Sizes, loop: Loop, left: int, op: str,
                   right: int | None) -> Bound | None:
    """A loop that tests an entry ``X[i]`` and, on every iteration, sets that
    entry to a value that fails the test (``while u[i] == 1: u[i] = 2;
    i = a[i]``) retires one entry of X per iteration: at most len(X) times.

    ``op`` is ``==`` or ``!=`` against a constant ``right``, or "truthy" /
    "falsy" (``while X[i]:`` / ``while not X[i]:``) with ``right`` None.
    """
    if op in ("==", "!=") and right is not None and nav.label(left) != "subscript":
        left, right = right, left
    if nav.label(left) != "subscript" or len(nav.kids(left)) != 2:
        return None
    if op in ("==", "!=") and (right is None or not _literal(nav, right)):
        return None
    if op not in ("==", "!=", "truthy", "falsy"):
        return None
    base, index = nav.kids(left)
    base_text, index_text = nav.text(base), nav.text(index)
    base_names = {nav.label(t) for t in _names_in(nav, base)}
    if any(_writes_in_loop(nav, loop, n) or _mutated_in_loop(nav, loop, n) for n in base_names):
        return None
    marks, others = [], []
    for stmt in loop.body:
        if stmt == loop.header or nav.label(stmt) != "expression_statement":
            continue
        assign = nav.kids(stmt)[0] if nav.kids(stmt) else None
        if assign is None or nav.label(assign) != "assignment":
            continue
        target, value = nav.kids(assign)[0], nav.kids(assign)[-1]
        if nav.label(target) != "subscript" or nav.text(nav.kids(target)[0]) != base_text:
            continue
        if nav.text(nav.kids(target)[1]) == index_text and _literal(nav, value) \
                and _runs_every_iteration(nav, loop, assign):
            marks.append((stmt, nav.text(value)))
        else:
            others.append(stmt)
    if not marks or others:
        return None
    mark_stmt, value = marks[0]
    fails = {"==": value != (nav.text(right) if right is not None else None),
             "!=": value == (nav.text(right) if right is not None else None),
             "truthy": value in FALSY, "falsy": value not in FALSY}[op]
    if not fails or any(v != value for _, v in marks):
        return None
    # the entry marked must be the one just tested: the index may not change before
    mark_line = nav.g.nodes[mark_stmt].line or 0
    for name in {nav.label(t) for t in _names_in(nav, index)}:
        if any((nav.g.nodes[w].line or 0) < mark_line for w in _writes_in_loop(nav, loop, name)):
            return None
    bound = _from_size(sizes.of(base), f"`{base_text}`")
    if bound.kind == "unknown":
        return bound
    return Bound(bound.kind, bound.degree,
                 f"marks one entry of `{base_text}` on every iteration")


def _literal(nav: _Graph, node: int) -> bool:
    node = _strip_parens(nav, node)
    return _is_constant_expr(nav, node) or (
        nav.is_token(node) and (nav.label(node) in LITERAL_KEYWORDS or STRING.match(nav.label(node))
                                is not None)) or nav.label(node) == "string"


def _moves_every_iteration(nav: _Graph, loop: Loop, cond: int) -> bool:
    """True if every name the loop changes in the condition is changed on
    every iteration (not inside an if, try or inner loop)."""
    changing = {nav.label(t) for t in _names_in(nav, cond)
                if _writes_in_loop(nav, loop, nav.label(t))}
    return bool(changing) and all(_runs_every_iteration(nav, loop, w)
                                  for name in changing for w in _writes_in_loop(nav, loop, name))


def _runs_every_iteration(nav: _Graph, loop: Loop, node: int) -> bool:
    """True if code in the loop body is not inside an if, try, loop, function
    or conditional expression within the loop: it runs on every iteration
    that gets that far."""
    for a in nav.ancestors(node):
        if a == loop.header:
            return True
        if nav.label(a) in ("if_statement", "elif_clause", "else_clause", "try_statement",
                            "except_clause", "for_statement", "while_statement",
                            "function_definition", "lambda", "with_statement",
                            "conditional_expression", "boolean_operator"):
            return False
    return False


def _mutated_in_loop(nav: _Graph, loop: Loop, name: str) -> bool:
    """True if the loop body grows the container `name`: name.append(...),
    heappush(name, ...) and the like."""
    for stmt in loop.body:
        for t in _statement_tokens(nav, stmt):
            parent = nav.parent.get(t)
            if nav.label(t) != name or parent is None:
                continue
            if nav.label(parent) == "attribute":
                parts = nav.kids(parent)
                if parts and parts[0] == t and nav.label(parts[-1]) in MUTATORS:
                    return True
            elif nav.label(parent) == "argument_list" and nav.kids(parent)[:1] == [t]:
                call = nav.parent.get(parent)
                func = nav.kids(call)[0] if call is not None and nav.kids(call) else None
                if func is not None and nav.label(func) == "attribute":
                    func = nav.kids(func)[-1]
                if func is not None and nav.label(func) in MUTATORS:
                    return True
    return False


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


def _item_write(nav: _Graph, token: int) -> bool:
    """True for the name in ``name[k] = v`` or ``name.x = v``."""
    parent = nav.parent.get(token)
    return parent is not None and nav.label(parent) in ("subscript", "attribute")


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


def _update(nav: _Graph, write: int, midpoints: set[str], loop: Loop | None = None,
            depth: int = 0) -> str:
    """How an assignment changes a counter: halve, double, dec, inc, mid or other.

    A step is a constant or, given the loop, an amount the loop never
    changes (``lo -= val``). Adding a term that itself grows geometrically in
    the loop (``total += 9 * 10 ** k`` with ``k += 1``) counts as doubling.
    """
    node = nav.parent.get(write)
    label = nav.label(node)
    kids = nav.kids(node)
    name = nav.label(write)

    def step(value: int) -> bool:
        return _is_constant_expr(nav, value) or (
            loop is not None and _invariant(nav, loop, value, exclude=name))

    def geometric(value: int) -> bool:
        return loop is not None and depth < 3 and _grows_geometrically(
            nav, loop, value, midpoints, depth)

    if label == "augmented_assignment" and len(kids) == 3:
        op, value = nav.label(kids[1]), kids[2]
        if op in ("//=", ">>=", "/=") and step(value):
            return "halve"
        if op in ("*=", "<<=") and step(value):
            return "double"
        if op == "-=" and step(value):
            return "dec"
        if op == "+=" and step(value):
            return "inc"
        if op == "+=" and geometric(value):
            return "double"
        return "other"
    if label == "assignment" and len(kids) >= 2 and kids[0] == write:
        value = _strip_parens(nav, kids[-1])
        if nav.label(value) == "binary_operator":
            left, op, right = nav.kids(value)
            left, op_text = _strip_parens(nav, left), nav.label(op)
            if nav.is_token(left) and nav.label(left) == name and step(right):
                return {"//": "halve", ">>": "halve", "/": "halve", "*": "double",
                        "<<": "double", "-": "dec", "+": "inc"}.get(op_text, "other")
            if nav.is_token(left) and nav.label(left) == name and op_text == "+" \
                    and geometric(right):
                return "double"
            if nav.is_token(left) and nav.label(left) in midpoints and op_text in "+-":
                return "mid"
        if nav.is_token(value) and nav.label(value) in midpoints:
            return "mid"
    return "other"


def _invariant(nav: _Graph, loop: Loop, node: int, exclude: str | None = None) -> bool:
    """True if no name in the expression is assigned inside the loop (so its
    value is the same on every iteration). Calls are not trusted."""
    if any(nav.label(n) == "call" for n in _subtree(nav, node)):
        return False
    names = _names_in(nav, node)
    return bool(names) and all(
        nav.label(t) != exclude and not _writes_in_loop(nav, loop, nav.label(t)) for t in names)


def _grows_geometrically(nav: _Graph, loop: Loop, value: int, midpoints: set[str],
                         depth: int) -> bool:
    """True if the expression grows geometrically from one iteration to the
    next: ``c ** k`` (or ``1 << k``) with k counting up in the loop, or a
    name the loop multiplies by a constant (``m *= 10``)."""
    for node in _subtree(nav, value):
        if nav.label(node) == "binary_operator":
            kids = nav.kids(node)
            if len(kids) == 3 and nav.label(kids[1]) in ("**", "<<"):
                exponent = [nav.label(t) for t in _names_in(nav, kids[2])]
                if exponent and all(_updates(nav, loop, n, midpoints, depth + 1) == {"inc"}
                                    for n in exponent):
                    return True
        elif nav.is_token(node) and NAME.match(nav.label(node)):
            ups = _updates(nav, loop, nav.label(node), midpoints, depth + 1)
            if ups == {"double"}:
                return True
    return False


def _updates(nav: _Graph, loop: Loop, name: str, midpoints: set[str], depth: int = 0) -> set[str]:
    return {_update(nav, w, midpoints, loop, depth) for w in _writes_in_loop(nav, loop, name)}


def _subtree(nav: _Graph, node: int):
    stack = [node]
    while stack:
        n = stack.pop()
        yield n
        stack.extend(nav.children.get(n, []))


def _strip_parens(nav: _Graph, node: int) -> int:
    while nav.label(node) == "parenthesized_expression" and len(nav.kids(node)) == 1:
        node = nav.kids(node)[0]
    return node


def _is_constant_expr(nav: _Graph, node: int) -> bool:
    toks = [nav.label(t) for t in nav.tokens(node)]
    return all(NUMBER.match(t) or t in "+-*()" for t in toks) and any(NUMBER.match(t) for t in toks)


def _midpoint_names(nav: _Graph, loop: Loop) -> set[str]:
    """Names assigned a midpoint inside the loop: a value halved by a constant,
    such as (a + b) // 2, a + (b - a) // 2 or (a + b) / 2."""
    names = set()
    for stmt in loop.body:
        for t in _statement_tokens(nav, stmt):
            if not _is_write(nav, t):
                continue
            node = nav.parent.get(t)
            if nav.label(node) != "assignment":
                continue
            value = nav.kids(node)[-1]
            for sub in _subtree(nav, value):
                if nav.label(sub) != "binary_operator" or len(nav.kids(sub)) != 3:
                    continue
                _, op, right = nav.kids(sub)
                if nav.label(op) in ("//", ">>", "/") and _is_constant_expr(nav, right):
                    names.add(nav.label(t))  # (lo + hi) // 2, lo + (hi - lo) // 2
                    break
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
    cond = _strip_parens(nav, cond)
    if nav.label(cond) in ("True", "1"):
        exits = _exit_conditions(nav, loop)
        if exits:
            return _while_true_bound(nav, sizes, loop, exits)
    return _condition_bound(nav, sizes, loop, cond)


NEGATED = {"<": ">=", "<=": ">", ">": "<=", ">=": "<", "==": "!=", "!=": "=="}


def _exit_conditions(nav: _Graph, loop: Loop) -> list[int]:
    """Conditions C of ``if C: ... break`` (or return) that the loop body runs
    on every iteration: the loop goes on only while each C is false."""
    found = []
    block = next((k for k in nav.kids(loop.header) if nav.label(k) == "block"), None)
    for stmt in nav.kids(block) if block is not None else []:
        if nav.label(stmt) != "if_statement":
            continue
        kids = nav.kids(stmt)
        body = next((k for k in kids if nav.label(k) == "block"), None)
        if body is None or any(nav.label(k) in ("elif_clause", "else_clause") for k in kids):
            continue
        if any(nav.label(k) in ("break_statement", "return_statement") for k in nav.kids(body)):
            found.append(_strip_parens(nav, kids[1]))
    return found


def _while_true_bound(nav: _Graph, sizes: _Sizes, loop: Loop, exits: list[int]) -> Bound:
    """``while True:`` left by ``if C: break``: bound it as ``while not C``.
    With several exits the loop stops at the first, as with ``and``."""
    parts = []
    for c in exits:
        kids = nav.kids(c)
        if nav.label(c) == "comparison_operator" and len(kids) == 3 \
                and nav.label(kids[1]) in NEGATED:
            bound = _comparison_bound(nav, sizes, loop, c, _strip_parens(nav, kids[0]),
                                      NEGATED[nav.label(kids[1])], _strip_parens(nav, kids[2]))
        elif nav.label(c) == "not_operator":
            bound = _condition_bound(nav, sizes, loop, _strip_parens(nav, kids[-1]))
        else:
            bound = unknown(f"exit condition `{nav.text(c)}` is not a simple comparison")
        parts.append((bound, c))
    known = [b for b, _ in parts if b.kind != "unknown"]
    if not known:
        return unknown(f"`while True` whose exits ({', '.join(nav.text(c) for c in exits)}) "
                       f"have no known bound")
    sure = [b for b, c in parts if b.kind != "unknown" and _moves_every_iteration(nav, loop, c)]
    bound = min(sure, key=_rank) if sure else max(known, key=_rank)
    return Bound(bound.kind, bound.degree, f"`while True` until an exit: {bound.reason}")


def _rank(b: Bound) -> tuple[int, int]:
    """Order bounds by growth: constant < log n < n < n^2 < ... < 2^n."""
    if b.kind == "exp":
        return (EXP, 0)
    if b.kind == "log":
        return (0, 1)
    return (b.degree, 0) if b.degree == 0 else (b.degree, 2)


def _larger(a: Bound, b: Bound) -> Bound:
    return a if _rank(a) >= _rank(b) else b


def describe_log(size: Size, why: str) -> Bound:
    if size is None:
        return unknown(f"cannot tell how large the counter starts ({why})")
    if size == 0:
        return constant(f"{why}, starting from a constant")
    return Bound("poly", 1, why) if size >= EXP else Bound("log", 0, why)


def _condition_bound(nav: _Graph, sizes: _Sizes, loop: Loop, cond: int) -> Bound:
    # while A and B: the loop stops as soon as either fails, so if both are
    # bounded, the larger bound holds for the loop
    # while A or B: it runs while either holds, so both need a bound.
    if nav.label(cond) == "boolean_operator":
        kids = nav.kids(cond)
        if len(kids) == 3 and nav.label(kids[1]) in ("and", "or"):
            nodes = [_strip_parens(nav, k) for k in (kids[0], kids[2])]
            parts = [_condition_bound(nav, sizes, loop, k) for k in nodes]
            known = [b for b in parts if b.kind != "unknown"]
            if not known or (nav.label(kids[1]) == "or" and len(known) < 2):
                return unknown(f"a part of `{nav.text(cond)}` has no known bound")
            # A and B: a part whose counter moves on every iteration bounds the
            # loop on its own, so the smallest such bound holds. Otherwise (as
            # in a merge, where each counter moves on some iterations only)
            # the larger bound is taken.
            sure = [b for b, k in zip(parts, nodes, strict=True)
                    if b.kind != "unknown" and _moves_every_iteration(nav, loop, k)]
            if nav.label(kids[1]) == "and" and sure:
                bound = min(sure, key=_rank)
                return Bound(bound.kind, bound.degree, bound.reason)
            bound = known[0] if len(known) == 1 else _larger(*known)
            return Bound(bound.kind, bound.degree, " and ".join(b.reason for b in known))
    midpoints = _midpoint_names(nav, loop)

    def updates(name: str) -> set[str]:
        return _updates(nav, loop, name, midpoints)

    # binary search: every name the loop changes in the condition only takes
    # midpoint values (while lo <= hi, while r - l > 1, while hi > lo + 1)
    changing = [t for t in _names_in(nav, cond) if _writes_in_loop(nav, loop, nav.label(t))]
    if changing and all(updates(nav.label(t)) <= {"mid"} for t in changing) \
            and nav.label(cond) == "comparison_operator":
        size = _max(*(_initial_size(nav, sizes, loop, t) for t in changing))
        names = "`..`".join(dict.fromkeys(nav.label(t) for t in changing))
        return describe_log(size, f"`{names}` halve around a midpoint")
    # every name the loop changes in the condition is divided by an amount the
    # loop does not change (while n % i == 0: n //= i): at most log n times
    if changing and all(updates(nav.label(t)) == {"halve"} for t in changing):
        size = _max(*(_initial_size(nav, sizes, loop, t) for t in changing))
        names = "`, `".join(dict.fromkeys(nav.label(t) for t in changing))
        return describe_log(size, f"`{names}` is divided on every change")

    def describe(kind: str, size: Size, why: str) -> Bound:
        if size is None:
            return unknown(f"cannot tell how large the counter starts ({why})")
        if size == 0:
            return constant(f"{why}, starting from a constant")
        if kind == "log":
            return Bound("poly", 1, why) if size >= EXP else Bound("log", 0, why)
        return Bound("exp", 0, why) if size >= EXP else Bound("poly", size, why)

    label = nav.label(cond)
    # while q: / while len(q) > 0: with an item taken from q every iteration
    # and nothing added to it, the loop runs as many times as q has items
    drained = _drained_container(nav, loop, cond)
    if drained is not None:
        bound = _from_size(sizes.of(drained), f"`{nav.text(drained)}`")
        if bound.kind == "unknown":
            return bound
        constant_size = bound.kind == "poly" and bound.degree == 0
        grows = "has a constant size" if constant_size else "grows with the input"
        return Bound(bound.kind, bound.degree,
                     f"takes an item from `{nav.text(drained)}` every iteration, which {grows}")
    # while X[i]: / while not X[i]: with X[i] marked on every iteration
    if label == "subscript":
        marked = _marking_bound(nav, sizes, loop, cond, "truthy", None)
        if marked is not None:
            return marked
    if label == "not_operator" and nav.label(_strip_parens(nav, nav.kids(cond)[-1])) == "subscript":
        marked = _marking_bound(nav, sizes, loop, _strip_parens(nav, nav.kids(cond)[-1]),
                                "falsy", None)
        if marked is not None:
            return marked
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
    return _comparison_bound(nav, sizes, loop, cond, left, op, right)


def _comparison_bound(nav: _Graph, sizes: _Sizes, loop: Loop, cond: int, left: int, op: str,
                      right: int) -> Bound:
    """Bound of a loop that runs while ``left op right`` holds."""
    midpoints = _midpoint_names(nav, loop)

    def updates(name: str) -> set[str]:
        return _updates(nav, loop, name, midpoints)

    def describe(kind: str, size: Size, why: str) -> Bound:
        if size is None:
            return unknown(f"cannot tell how large the counter starts ({why})")
        if size == 0:
            return constant(f"{why}, starting from a constant")
        if kind == "log":
            return Bound("poly", 1, why) if size >= EXP else Bound("log", 0, why)
        return Bound("exp", 0, why) if size >= EXP else Bound("poly", size, why)

    marked = _marking_bound(nav, sizes, loop, left, op, right)
    if marked is not None:
        return marked
    if op not in COMPARE_FLIP or op == "==":
        return unknown(f"condition uses `{op}`")

    left_name = nav.label(left) if nav.is_token(left) and NAME.match(nav.label(left)) else None
    right_name = nav.label(right) if nav.is_token(right) and NAME.match(nav.label(right)) else None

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
    # a scan: while a[i] != x: i += 1 stops by the end of a at the latest
    for node in _subtree(nav, cond):
        if nav.label(node) != "subscript" or len(nav.kids(node)) != 2:
            continue
        base, index = nav.kids(node)
        index = _strip_parens(nav, index)
        if nav.is_token(index) and NAME.match(nav.label(index)) \
                and updates(nav.label(index)) in ({"inc"}, {"dec"}) \
                and not any(_writes_in_loop(nav, loop, nav.label(t))
                            or _mutated_in_loop(nav, loop, nav.label(t))
                            for t in _names_in(nav, base)):
            return describe("poly", sizes.of(base),
                            f"`{nav.label(index)}` steps through `{nav.text(base)}`")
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
# Kinds of container (see _Sizes.kind)
SEQUENCE_CALLS = {"list", "tuple", "sorted", "str", "bytes", "bytearray", "deque"}
HASHED_CALLS = {"set", "frozenset", "dict", "Counter", "defaultdict", "OrderedDict"}
SEQUENCE_METHODS = {"split", "rsplit", "strip", "rstrip", "lstrip", "lower", "upper", "replace",
                    "join", "values", "splitlines", "readlines"}
# Operations whose cost depends on the kind: linear on a sequence only
SEQUENCE_ONLY_METHODS = {"remove"}
# Calls costing log n in the size of their first argument (a sorted list or a heap)
LOG_CALLS = {"bisect", "bisect_left", "bisect_right", "heappush", "heappop", "heappushpop",
             "heapreplace"}
# Linear in their first argument: heapify, and insort (inserting shifts the list)
LINEAR_FIRST_ARGUMENT_CALLS = {"heapify", "insort", "insort_left", "insort_right"}


@dataclass(frozen=True)
class CallCost:
    """The cost of one built-in call, in the size of the data it goes through
    (a degree of n, None if unknown): ``kind`` is "linear" (n), "sort"
    (n log n) or "log" (log n, e.g. bisect and heappush)."""

    node: int
    line: int
    name: str
    loop: int | None  # header of the loop that runs the call on every iteration
    size: Size
    kind: str
    reason: str

    @property
    def sorts(self) -> bool:
        return self.kind == "sort"


def call_costs(graph: ProgramGraph, loops: list[Loop],
               input_funcs: frozenset[str] = frozenset(),
               env: Environment = NO_ENVIRONMENT) -> list[CallCost]:
    """The built-in calls of the function whose cost grows with the input.

    Calls of constant cost (``len(xs)``, ``max(a, b)``, ``sorted([3, 1, 2])``)
    are left out, and so are linear passes over input as it is read
    (``list(map(int, input().split()))``): n measures the whole input.
    Operations whose cost depends on the container, ``x in xs``,
    ``xs.remove(x)`` and ``xs.pop(i)``, are costed only when xs is known to
    be a sequence (list, tuple, string): on a set or dict they take constant
    time.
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
        costed = _costed_call(nav, node.id) or _sequence_call(nav, sizes, node.id)
        if costed is None or _unpacked(nav, node.id):
            continue
        name, data, kind = costed
        if data is not None and kind == "linear" and _reads_input(nav, sizes, data):
            continue  # converting a line as it is read: part of reading the input
        size = sizes.of(data) if data is not None else None
        if size == 0:
            continue
        what = f"`{nav.text(data)}`" if data is not None else "its argument"
        reason = (f"{name} goes through {what}, which "
                  + ("has an unknown size" if size is None else "grows with the input"))
        found.append((node, name, size, kind, reason))

    for node in graph.find("comparison_operator", "syntax"):
        if _in_nested_scope(node.id, parents, root, graph):
            continue
        tokens = [nav.label(k) for k in nav.children.get(node.id, [])]
        if "in" not in tokens:
            continue
        container = nav.children[node.id][-1]
        if sizes.kind(container) != "seq":
            continue
        size = sizes.of(container)
        if size == 0:
            continue
        reason = (f"`in` searches through `{nav.text(container)}`, which "
                  + ("has an unknown size" if size is None else "grows with the input"))
        found.append((node, "in", size, "linear", reason))

    placed = loops_running(graph, [node.id for node, *_ in found])
    return [CallCost(node.id, node.line or 0, name, placed[node.id], size, kind, reason)
            for node, name, size, kind, reason in found]


def _costed_call(nav: _Graph, call: int) -> tuple[str, int | None, str] | None:
    """(name, the node the call goes through, kind of cost) for a call in the
    cost table, else None."""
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
            return name, args[0], "sort"
        if name in LINEAR_CALLS and (len(args) == 1 or (name == "sum" and args)):
            return name, args[0], "linear"
        if name in CONVERSION_CALLS and len(args) == 1:
            return name, args[0], "linear"
        if name in LOG_CALLS and args:
            return name, args[0], "log"
        if name in LINEAR_FIRST_ARGUMENT_CALLS and args:
            return name, args[0], "linear"
        return None
    if nav.label(func) == "attribute":
        parts = nav.kids(func)
        name, receiver = nav.label(parts[-1]), parts[0]
        if nav.is_token(receiver) and nav.label(receiver) in SELF_NAMES:
            return None  # self.count(...) is the class's own method, not list.count
        if name in SORTING_METHODS:
            return f".{name}", receiver, "sort"
        if name in LINEAR_METHODS:
            return f".{name}", receiver, "linear"
        if name in LINEAR_ARGUMENT_METHODS and args:
            return f".{name}", args[0], "linear"
        # bisect.bisect_left(a, x), heapq.heappush(h, x): module functions
        if name in LOG_CALLS and args:
            return name, args[0], "log"
        if name in LINEAR_FIRST_ARGUMENT_CALLS and args:
            return name, args[0], "linear"
    return None


SEQUENCE_TYPES = re.compile(r"^\W*(typing\.)?(list|List|tuple|Tuple|str|bytes|Sequence|"
                            r"MutableSequence|deque|Deque)\b")
HASHED_TYPES = re.compile(r"^\W*(typing\.)?(set|Set|frozenset|FrozenSet|dict|Dict|Mapping|"
                          r"MutableMapping|Counter|DefaultDict|defaultdict|AbstractSet)\b")


def _annotated_kind(nav: _Graph, param: int) -> str | None:
    """The kind of container a parameter's type hint names (``xs: list[int]``
    is a sequence, ``seen: set[str]`` hashed); None without a hint. ``*args``
    is a tuple."""
    parent = nav.parent.get(param)
    label = nav.label(parent) if parent is not None else ""
    if label == "list_splat_pattern":
        return "seq"
    if label not in ("typed_parameter", "typed_default_parameter"):
        return None
    hint = next((k for k in nav.kids(parent) if nav.label(k) == "type"), None)
    text = nav.text(hint) if hint is not None else ""
    if SEQUENCE_TYPES.match(text):
        return "seq"
    if HASHED_TYPES.match(text):
        return "hash"
    return None


def _sequence_call(nav: _Graph, sizes: _Sizes, call: int) -> tuple[str, int, str] | None:
    """Methods that are linear on a list but constant on a set or dict:
    ``xs.remove(x)``, and ``xs.pop(i)`` other than from the end."""
    kids = nav.kids(call)
    if len(kids) < 2 or nav.label(kids[0]) != "attribute":
        return None
    parts = nav.kids(kids[0])
    name, receiver = nav.label(parts[-1]), parts[0]
    args = [a for a in nav.kids(kids[1]) if nav.label(a) != "keyword_argument"]
    if name in SEQUENCE_ONLY_METHODS or (name == "pop" and args
                                          and nav.text(args[0]) not in ("- 1", "-1")):
        if sizes.kind(receiver) == "seq":
            return f".{name}", receiver, "linear"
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
