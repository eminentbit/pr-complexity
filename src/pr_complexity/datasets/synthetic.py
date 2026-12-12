"""A synthetic dataset whose answers are known by construction (T6).

Every function is built from parts whose costs are known, so its
worst-case complexity class and external-call counts follow from how it was
built, not from running the analysis or judging the code afterwards.

A function is up to three blocks run one after another. A block is a chain
of up to three nested loops with one piece of work at the innermost level.
Each loop runs a known number of times:

=========  ===========================================  ==========
kind       code                                          runs
=========  ===========================================  ==========
param      ``for x in xs:``                              n
range      ``for i in range(n):``                        n
count      ``i = 0`` / ``while i < n:`` ... ``i += 1``   n
const      ``for i in range(K):`` (K from 2 to 9)        1
halve      ``m = n`` / ``while m > 1:`` ... ``m //= 2``  log n
double     ``m = 1`` / ``while m < n:`` ... ``m *= 2``   log n
subsets    ``for mask in range(1 << n):``                2^n
=========  ===========================================  ==========

and so does the work: plain arithmetic (1), ``sorted(xs)`` (n log n),
membership in the list ``xs`` (n) or in a set built once from it (1, after
an O(n) ``set(xs)``), and a database call ``db.execute(...)`` (1, but
counted as an external call). A block costs the product of its loops'
counts and its work; the function costs as much as its most expensive
block (and set-up). A database call runs as many times as the product of
the loops around it.

Recursive functions use the three shapes in the scope: one call on n - 1
(O(n)), two calls on n/2 with a linear merge (O(n log n)) and two calls on
n - 1 (exponential).

Noise that changes nothing in the worst case is added at random: an early
return for an empty input, helper variables, extra branches and comments.

Pairs stand for pull requests: a function and a changed copy of it. Each
change is chosen to make things worse (a regression: a loop nested deeper,
a constant range made to grow, a halving counter made to count, a set
lookup made a list scan, sorting moved into a loop, a database call moved
into a loop), better (an improvement: one of those run backwards) or
neither (renamed variables, edited comments, reordered blocks, added
constant-time code or a constant loop). The label is then worked out again
from the two versions' costs, by the scope's rule (section 4.4): a
regression is a higher cost, or an external call that can run more times
than before with a count that grows with n. Pair costs may have no class of
their own (n^2 log n), and are written out then.

Everything is generated from one seed, so the dataset is rebuilt exactly.
"""

from __future__ import annotations

import copy
import json
import random
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_SEED = 2026
DEFAULT_DIR = Path("synthetic")

# --------------------------------------------------------------------------
# Costs: n^degree * (log n)^logs, or exponential
# --------------------------------------------------------------------------


@dataclass(frozen=True, order=True)
class Cost:
    exponential: bool = False
    degree: int = 0
    logs: int = 0

    def times(self, other: Cost) -> Cost:
        return Cost(self.exponential or other.exponential, self.degree + other.degree,
                    self.logs + other.logs)

    @property
    def label(self) -> str | None:
        """The complexity class, or None when the cost has no class of its own."""
        if self.exponential:
            return "exponential" if self.degree == 0 and self.logs == 0 else None
        return {(0, 0): "O(1)", (0, 1): "O(log n)", (1, 0): "O(n)", (1, 1): "O(n log n)",
                (2, 0): "O(n^2)", (3, 0): "O(n^3)"}.get((self.degree, self.logs))

    @property
    def name(self) -> str:
        """The class, or the cost written out when it has no class (O(n^2 log n))."""
        return self.label or f"O({self.count})"

    @property
    def count(self) -> str:
        """As a number of times: 1, n, n^2, log n, ..."""
        if self.exponential:
            return "2^n"
        power = "" if self.degree == 0 else "n" if self.degree == 1 else f"n^{self.degree}"
        log = "" if self.logs == 0 else "log n" if self.logs == 1 else f"log^{self.logs} n"
        return " ".join(p for p in (power, log) if p) or "1"


ONE, LOG, N, EXP = Cost(), Cost(logs=1), Cost(degree=1), Cost(exponential=True)
LOOP_COST = {"param": N, "range": N, "count": N, "const": ONE, "halve": LOG, "double": LOG,
             "subsets": EXP}
WORK_COST = {"add": ONE, "sorted": Cost(degree=1, logs=1), "list_in": N, "set_in": ONE,
             "db": ONE}

# --------------------------------------------------------------------------
# Specifications
# --------------------------------------------------------------------------


@dataclass
class Loop:
    kind: str
    var: str
    const: int = 3  # K for "const" loops


@dataclass
class Block:
    loops: list[Loop]
    work: str
    helper: bool = False  # a helper variable at the innermost level
    branch: bool = False  # an extra if/else at the innermost level

    def cost(self) -> Cost:
        total = ONE
        for loop in self.loops:
            total = total.times(LOOP_COST[loop.kind])
        return total.times(WORK_COST[self.work])

    def db_count(self) -> Cost | None:
        if self.work != "db":
            return None
        total = ONE
        for loop in self.loops:
            total = total.times(LOOP_COST[loop.kind])
        return total


@dataclass
class Function:
    name: str
    blocks: list[Block]
    acc: str = "total"
    guard: bool = False  # early return for an empty input
    comment: str = ""
    extra: list[str] = field(default_factory=list)  # constant-time lines added at the start

    @property
    def uses_set(self) -> bool:
        return any(b.work == "set_in" for b in self.blocks)

    @property
    def uses_db(self) -> bool:
        return any(b.work == "db" for b in self.blocks)

    def cost(self) -> Cost:
        costs = [b.cost() for b in self.blocks]
        if self.uses_set:
            costs.append(N)  # seen = set(xs)
        return max(costs, default=ONE)

    def external(self) -> dict[str, str]:
        counts = [c for b in self.blocks if (c := b.db_count()) is not None]
        return {"db.execute": max(counts).count} if counts else {}


@dataclass
class Recursive:
    name: str
    shape: str  # "linear", "divide", "branching"
    var: str = "n"
    comment: str = ""

    def cost(self) -> Cost:
        return {"linear": N, "divide": Cost(degree=1, logs=1), "branching": EXP}[self.shape]

    def external(self) -> dict[str, str]:
        return {}


# --------------------------------------------------------------------------
# Rendering
# --------------------------------------------------------------------------

LOOP_VARS = ["i", "j", "k", "a", "b", "c", "x", "y", "item", "value", "p", "q"]
COUNTERS = ["m", "r", "s", "t", "u", "w", "step", "left"]
ACCUMULATORS = ["total", "count", "acc", "result", "score", "hits"]
COMMENTS = ["# go through the input", "# accumulate the answer", "# main work",
            "# simple scan", "# TODO: tidy up", "# keep a running total"]


def render(fn: Function | Recursive) -> str:
    if isinstance(fn, Recursive):
        return _render_recursive(fn)
    lines = [f"def {fn.name}(xs: list[int], n: int, db):"]
    if fn.comment:
        lines.append(f"    {fn.comment}")
    if fn.guard:
        lines += ["    if not xs:", "        return 0"]
    lines.extend(f"    {line}" for line in fn.extra)
    lines.append(f"    {fn.acc} = 0")
    if fn.uses_set:
        lines.append("    seen = set(xs)")
    for block in fn.blocks:
        lines.extend(_render_block(block, fn.acc, 1))
    lines.append(f"    return {fn.acc}")
    return "\n".join(lines) + "\n"


def _render_block(block: Block, acc: str, depth: int) -> list[str]:
    pad = "    " * depth
    if not block.loops:
        return [pad + line for line in _work(block, acc, "n")]
    loop, rest = block.loops[0], Block(block.loops[1:], block.work, block.helper, block.branch)
    v = loop.var
    if loop.kind == "param":
        head, before, after = [f"for {v} in xs:"], [], []
    elif loop.kind == "range":
        head, before, after = [f"for {v} in range(n):"], [], []
    elif loop.kind == "const":
        head, before, after = [f"for {v} in range({loop.const}):"], [], []
    elif loop.kind == "subsets":
        head, before, after = [f"for {v} in range(1 << n):"], [], []
    elif loop.kind == "count":
        head, before, after = [f"while {v} < n:"], [f"{v} = 0"], [f"{v} += 1"]
    elif loop.kind == "halve":
        head, before, after = [f"while {v} > 1:"], [f"{v} = n"], [f"{v} //= 2"]
    elif loop.kind == "double":
        head, before, after = [f"while {v} < n:"], [f"{v} = 1"], [f"{v} *= 2"]
    else:
        raise ValueError(loop.kind)
    inner = _render_block(rest, acc, depth + 1) if rest.loops else [
        "    " * (depth + 1) + line for line in _work(rest, acc, v)]
    return ([pad + line for line in before + head] + inner
            + ["    " * (depth + 1) + line for line in after])


def _work(block: Block, acc: str, v: str) -> list[str]:
    value = v
    lines = []
    if block.helper:
        lines.append(f"tmp = {v} * 2 + 1")
        value = "tmp"
    if block.work == "add":
        body = [f"{acc} += {value} % 7"]
    elif block.work == "sorted":
        body = [f"{acc} += sorted(xs)[0]"]
    elif block.work == "list_in":
        body = [f"if {value} in xs:", f"    {acc} += 1"]
    elif block.work == "set_in":
        body = [f"if {value} in seen:", f"    {acc} += 1"]
    elif block.work == "db":
        body = [f'db.execute("UPDATE stats SET hits = hits + 1 WHERE id = ?", ({value},))']
    else:
        raise ValueError(block.work)
    if block.branch:
        lines += [f"if {v} % 2 == 0:"] + [f"    {line}" for line in body]
        lines += ["else:", f"    {acc} -= 1"]
    else:
        lines += body
    return lines


def _render_recursive(fn: Recursive) -> str:
    n = fn.var
    head = [f"def {fn.name}({n}: int) -> int:"] + ([f"    {fn.comment}"] if fn.comment else [])
    if fn.shape == "linear":
        body = [f"    if {n} <= 0:", "        return 0", f"    return {fn.name}({n} - 1) + {n}"]
    elif fn.shape == "branching":
        body = [f"    if {n} < 2:", f"        return {n}",
                f"    return {fn.name}({n} - 1) + {fn.name}({n} - 2)"]
    else:  # divide: merge sort on range(n)
        head = [f"def {fn.name}(xs: list[int]) -> list[int]:"] + (
            [f"    {fn.comment}"] if fn.comment else [])
        body = ["    if len(xs) <= 1:", "        return xs",
                "    mid = len(xs) // 2",
                f"    left = {fn.name}(xs[:mid])",
                f"    right = {fn.name}(xs[mid:])",
                "    out = []",
                "    i = j = 0",
                "    while i < len(left) and j < len(right):",
                "        if left[i] <= right[j]:",
                "            out.append(left[i])",
                "            i += 1",
                "        else:",
                "            out.append(right[j])",
                "            j += 1",
                "    return out + left[i:] + right[j:]"]
    return "\n".join(head + body) + "\n"


# --------------------------------------------------------------------------
# Random functions
# --------------------------------------------------------------------------

CLASSES = ["O(1)", "O(log n)", "O(n)", "O(n log n)", "O(n^2)", "O(n^3)", "exponential"]


class Generator:
    def __init__(self, seed: int = DEFAULT_SEED):
        self.rng = random.Random(seed)

    # parts -----------------------------------------------------------------

    def loop(self, used: set[str], allow_subsets: bool) -> Loop:
        rng = self.rng
        kinds = ["param", "range", "count", "const", "halve", "double"]
        weights = [5, 3, 3, 3, 3, 2]
        if allow_subsets:
            kinds.append("subsets")
            weights.append(1)
        kind = rng.choices(kinds, weights)[0]
        pool = COUNTERS if kind in ("count", "halve", "double") else LOOP_VARS
        if kind == "subsets":
            pool = ["mask", "subset", "bits"]
        var = rng.choice([v for v in pool if v not in used])
        used.add(var)
        return Loop(kind, var, rng.randint(2, 9))

    def block(self, used: set[str], first: bool) -> Block:
        rng = self.rng
        depth = rng.choices([0, 1, 2, 3], [1, 5, 4, 2])[0]
        loops = [self.loop(used, allow_subsets=first and i == 0) for i in range(depth)]
        work = rng.choices(["add", "sorted", "list_in", "set_in", "db"], [6, 1, 2, 2, 2])[0]
        return Block(loops, work, helper=rng.random() < 0.2, branch=rng.random() < 0.2)

    def function(self, name: str) -> Function:
        rng = self.rng
        used: set[str] = set()
        blocks = [self.block(used, i == 0) for i in range(rng.choices([1, 2, 3], [5, 3, 1])[0])]
        return Function(name, blocks, acc=rng.choice(ACCUMULATORS),
                        guard=rng.random() < 0.25,
                        comment=rng.choice(COMMENTS) if rng.random() < 0.3 else "")

    def recursive(self, name: str) -> Recursive:
        rng = self.rng
        return Recursive(name, rng.choice(["linear", "divide", "branching"]),
                         var=rng.choice(["n", "k", "size"]),
                         comment=rng.choice(COMMENTS) if rng.random() < 0.3 else "")

    # datasets --------------------------------------------------------------

    def functions(self, per_class: int = 130, recursive_each: int = 30) -> list[dict]:
        """``per_class`` loop functions for each class, then
        ``recursive_each`` functions of each recursion shape."""
        wanted = {c: per_class for c in CLASSES}
        made: list[tuple[Function | Recursive, str]] = []
        tries = 0
        while any(wanted.values()):
            tries += 1
            if tries > 200_000:
                raise RuntimeError(f"could not fill classes: {wanted}")
            fn = self.function("f")
            label = fn.cost().label
            if label is None or not wanted.get(label):
                continue
            wanted[label] -= 1
            made.append((fn, "loops"))
        for shape in ("linear", "divide", "branching"):
            for _ in range(recursive_each):
                fn = self.recursive("f")
                fn.shape = shape
                made.append((fn, "recursion"))
        self.rng.shuffle(made)
        records = []
        for i, (fn, family) in enumerate(made):  # ids and names in the final order
            fn.name = f"f{i}"
            record = _function_record(fn, family)
            record["id"] = i
            records.append(record)
        return records

    def pairs(self, counts: dict[str, int] | None = None) -> list[dict]:
        """Pairs by intended kind; each label is worked out again from the costs."""
        counts = counts or {"regression": 200, "improvement": 100, "no change": 200}
        wanted = dict(counts)
        made: list[dict] = []
        tries = 0
        while any(wanted.values()):
            tries += 1
            if tries > 200_000:
                raise RuntimeError(f"could not fill pairs: {wanted}")
            base = self.function(f"g{len(made)}")
            if base.cost().label is None:
                continue
            kind = self.rng.choice([k for k, v in wanted.items() if v])
            change = self.mutate(base, kind)
            if change is None:
                continue
            mutation, before, after = change
            if max(before.cost().degree, after.cost().degree) > 4:
                continue
            record = _pair_record(len(made), before, after, mutation)
            if record["label"] != kind:
                continue  # e.g. nesting added in a block that is not the most expensive
            wanted[kind] -= 1
            made.append(record)
        return made

    # changes ---------------------------------------------------------------

    REVERSED = {"add_nesting": "remove_nesting", "const_to_param": "param_to_const",
                "halve_to_count": "count_to_halve", "set_to_list": "list_to_set",
                "sorted_into_loop": "sorted_out_of_loop", "db_into_loop": "db_out_of_loop"}

    def mutate(self, fn: Function, kind: str) -> tuple[str, Function, Function] | None:
        """(change, before, after). An improvement is a regression run
        backwards, so every kind of regression has its improvement."""
        options = {
            "regression": [self.add_nesting, self.const_to_param, self.halve_to_count,
                           self.set_to_list, self.sorted_into_loop, self.db_into_loop],
            "no change": [self.rename, self.edit_comment, self.reorder_blocks,
                          self.add_constant_code, self.add_constant_loop],
        }["no change" if kind == "no change" else "regression"]
        change = self.rng.choice(options)
        after = copy.deepcopy(fn)
        if change(after) is False:
            return None
        if kind == "improvement":
            return self.REVERSED[change.__name__], after, fn
        return change.__name__, fn, after

    def _dominant(self, fn: Function) -> Block:
        return max(fn.blocks, key=Block.cost)

    def add_nesting(self, fn: Function):
        block = self._dominant(fn)
        if len(block.loops) >= 3:
            return False
        used = {lp.var for b in fn.blocks for lp in b.loops}
        var = self.rng.choice([v for v in LOOP_VARS if v not in used])
        block.loops.append(Loop(self.rng.choice(["param", "range"]), var))
        return None

    def _swap_kind(self, fn: Function, old: tuple[str, ...], new: str):
        candidates = [lp for lp in self._dominant(fn).loops if lp.kind in old]
        if not candidates:
            return False
        loop = self.rng.choice(candidates)
        loop.kind = new
        if new in ("count", "halve", "double"):
            used = {lp.var for b in fn.blocks for lp in b.loops}
            loop.var = self.rng.choice([v for v in COUNTERS if v not in used])
        elif loop.var in COUNTERS:
            used = {lp.var for b in fn.blocks for lp in b.loops}
            loop.var = self.rng.choice([v for v in LOOP_VARS if v not in used])
        return None

    def const_to_param(self, fn: Function):
        return self._swap_kind(fn, ("const",), self.rng.choice(["param", "range"]))

    def halve_to_count(self, fn: Function):
        return self._swap_kind(fn, ("halve", "double"), "count")

    def _swap_work(self, fn: Function, old: str, new: str, need_loops: bool = False):
        blocks = [b for b in fn.blocks if b.work == old and (b.loops or not need_loops)]
        if not blocks:
            return False
        self.rng.choice(blocks).work = new
        return None

    def set_to_list(self, fn: Function):
        """A set lookup becomes a scan of the list (the dominant block's work
        becomes a lookup first, if it was not one)."""
        block = self._dominant(fn)
        if not block.loops or block.work in ("list_in", "sorted", "db"):
            return False
        block.work = "list_in"
        return None

    def sorted_into_loop(self, fn: Function):
        block = self._dominant(fn)
        if not block.loops or block.work in ("sorted", "db"):
            return False  # replacing a database call would make two changes at once
        block.work = "sorted"
        return None

    def db_into_loop(self, fn: Function):
        blocks = [b for b in fn.blocks if b.work == "db"]
        if blocks and len(blocks[0].loops) < 3:
            used = {lp.var for b in fn.blocks for lp in b.loops}
            blocks[0].loops.insert(0, Loop("param", self.rng.choice(
                [v for v in LOOP_VARS if v not in used])))
            return None
        loops = [b for b in fn.blocks if b.loops and b.work in ("add", "set_in")]
        if not loops:
            return False
        loops[0].work = "db"
        return None

    def rename(self, fn: Function):
        used = {lp.var for b in fn.blocks for lp in b.loops}
        loops = [lp for b in fn.blocks for lp in b.loops]
        if self.rng.random() < 0.5 or not loops:
            fn.acc = self.rng.choice([a for a in ACCUMULATORS if a != fn.acc])
            return None
        loop = self.rng.choice(loops)
        pool = COUNTERS if loop.kind in ("count", "halve", "double") else LOOP_VARS
        if loop.kind == "subsets":
            pool = ["mask", "subset", "bits"]
        free = [v for v in pool if v not in used]
        if not free:
            return False
        loop.var = self.rng.choice(free)
        return None

    def edit_comment(self, fn: Function):
        fn.comment = self.rng.choice([c for c in COMMENTS if c != fn.comment])
        return None

    def reorder_blocks(self, fn: Function):
        if len(fn.blocks) < 2:
            return False
        fn.blocks.reverse()
        return None

    def add_constant_code(self, fn: Function):
        fn.extra.append(self.rng.choice(["limit = n + 1", "flag = n > 0", "calls = 0",
                                         "label = 'stats'"]))
        return None

    def add_constant_loop(self, fn: Function):
        used = {lp.var for b in fn.blocks for lp in b.loops}
        var = self.rng.choice([v for v in LOOP_VARS if v not in used])
        fn.blocks.append(Block([Loop("const", var, self.rng.randint(2, 5))], "add"))
        return None


# --------------------------------------------------------------------------
# Records and labels
# --------------------------------------------------------------------------


def _function_record(fn: Function | Recursive, family: str) -> dict:
    record = {
        "id": None,
        "name": fn.name,
        "family": family,
        "source": render(fn),
        "complexity": fn.cost().label,
        "external_calls": fn.external(),
    }
    if isinstance(fn, Recursive):
        record["shape"] = fn.shape
    else:
        record["structure"] = [{"loops": [lp.kind for lp in b.loops], "work": b.work}
                               for b in fn.blocks]
    return record


def pair_label(before: Function, after: Function) -> str:
    """Regression, improvement or no change, by the scope's rule (4.4): a
    regression when the cost is higher OR an external call can run more
    times than before with a count that grows with n (either one is enough);
    otherwise an improvement when the cost is lower or an external call runs
    fewer times."""
    cb, ca = before.cost(), after.cost()
    db_before, db_after = _db_cost(before), _db_cost(after)
    more_calls = db_after is not None and db_after != ONE and (
        db_before is None or db_after > db_before)
    fewer_calls = db_before is not None and (db_after is None or db_after < db_before)
    if ca > cb or more_calls:
        return "regression"
    if ca < cb or fewer_calls:
        return "improvement"
    return "no change"


def _db_cost(fn: Function) -> Cost | None:
    counts = [c for b in fn.blocks if (c := b.db_count()) is not None]
    return max(counts) if counts else None


def _pair_record(i: int, before: Function, after: Function, mutation: str) -> dict:
    name = f"g{i}"
    before.name = after.name = name
    return {
        "id": i,
        "name": name,
        "mutation": mutation,
        "label": pair_label(before, after),
        "before": render(before),
        "after": render(after),
        "complexity": {"before": before.cost().name, "after": after.cost().name},
        "external_calls": {"before": before.external(), "after": after.external()},
    }


# --------------------------------------------------------------------------
# Files
# --------------------------------------------------------------------------


def generate(out: Path = DEFAULT_DIR, seed: int = DEFAULT_SEED) -> dict[str, int]:
    """Write functions.jsonl, pairs.jsonl, handcheck.md and handcheck.csv to ``out``."""
    gen = Generator(seed)
    functions = gen.functions()
    pairs = gen.pairs()
    out.mkdir(parents=True, exist_ok=True)
    _write_jsonl(out / "functions.jsonl", functions)
    _write_jsonl(out / "pairs.jsonl", pairs)
    _write_handcheck(out, functions, pairs, random.Random(seed + 1))
    return {"functions": len(functions), "pairs": len(pairs)}


def _write_jsonl(path: Path, records: list[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as f:
        for record in records:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")


def _write_handcheck(folder: Path, functions: list[dict], pairs: list[dict],
                     rng: random.Random) -> None:
    """A random sample of 70 functions and 30 pairs for a person to check
    by hand (scope 7.1): handcheck.md shows each one's code and label;
    handcheck.csv has a row per item to record whether the label is right."""
    import csv

    sample = [("function", r) for r in rng.sample(functions, 70)]
    sample += [("pair", r) for r in rng.sample(pairs, 30)]
    md = ["# Hand-check sample",
          "",
          "70 functions and 30 pairs drawn at random from the synthetic dataset (seed "
          "2027). For each one, work out the answer from the code yourself, then record "
          "in `handcheck.csv` whether the label below is right.",
          "",
          "- A function's label is its worst-case time-complexity class, with n the "
          "size of the input (`xs` has n items; `n` is about as large), and how many "
          "times `db.execute` can run.",
          "- A pair's label is `regression` when the after version has a higher cost, or "
          "can call `db.execute` more times with a count that grows with n; `improvement` "
          "when it is lower or calls fewer times; otherwise `no change`.",
          ""]
    rows = []
    for number, (kind, record) in enumerate(sample, 1):
        if kind == "function":
            calls = record["external_calls"].get("db.execute", "none")
            md += [f"## {number}. Function {record['id']}", "",
                   f"Label: **{record['complexity']}**, `db.execute` runs: **{calls}**", "",
                   "```python", record["source"].rstrip(), "```", ""]
            rows.append([number, "function", record["id"],
                         f"{record['complexity']}; db.execute: {calls}", "", ""])
        else:
            md += [f"## {number}. Pair {record['id']}", "",
                   f"Label: **{record['label']}** ({record['complexity']['before']} → "
                   f"{record['complexity']['after']}; `db.execute` "
                   f"{record['external_calls']['before'].get('db.execute', 'none')} → "
                   f"{record['external_calls']['after'].get('db.execute', 'none')})", "",
                   "Before:", "", "```python", record["before"].rstrip(), "```", "",
                   "After:", "", "```python", record["after"].rstrip(), "```", ""]
            rows.append([number, "pair", record["id"], record["label"], "", ""])
    (folder / "handcheck.md").write_text("\n".join(md), encoding="utf-8")
    with (folder / "handcheck.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["number", "kind", "id", "label", "label correct? (y/n)", "notes"])
        writer.writerows(rows)


def load(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


