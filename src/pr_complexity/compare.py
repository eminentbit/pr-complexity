"""Compare two versions of a file, function by function (T5).

Each function of the new version is matched by its qualified name with the
same function in the old version (the code on the target branch, after the
previous merged pull request), and both are estimated with the whole-file
analysis. A function is a regression when:

- its complexity class is higher than before (compared on the full cost, so
  n^4 -> n^5 also counts, though both are "unknown" as CodeComplex classes),
- or it now recurses, directly or through a call, where it did not before
  (decision D2: recursion is detected, not estimated, so a change that adds
  it is pushed back on; agreed with my supervisor on 25/11),
- or an external call (file, database, network, subprocess; see external.py)
  can now run more times than before, and the new count grows with the
  input: ``db.execute`` 1 -> n. A new call that runs once is not a
  regression; a new call inside a loop is.

Improvements, functions that became unknown for other reasons, and added or
removed functions are reported too, but do not count as regressions.

For each function that changed, the loops are matched between the versions
by their place in the nesting (kind and position among their siblings), so
each loop's bound can be shown before and after.

Limits: a renamed function is seen as one removed and one added; loops are
matched by position, so moving a loop before another one pairs them wrongly.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .analysis import Estimate
from .external import Patterns, count_text, grows, load_patterns, summarise
from .loops import Loop
from .program import analyse_program

TOP_LEVEL = "<top level>"

WORSE = "worse"
RECURSION_ADDED = "recursion added"
BETTER = "better"
SAME = "same"
NOW_UNKNOWN = "now unknown"
NOW_KNOWN = "now known"
ADDED = "added"
REMOVED = "removed"
REGRESSIONS = (WORSE, RECURSION_ADDED)


@dataclass
class LoopChange:
    """One loop, before and after. A side is None when the loop is not there."""

    kind: str
    line_before: int | None
    line_after: int | None
    before: str | None  # the bound, e.g. "O(n)"
    after: str | None

    @property
    def changed(self) -> bool:
        return self.before != self.after


@dataclass
class ExternalChange:
    """How many times one external call can run, before and after. ``before``
    is MISSING when the old version did not make the call; a count is None
    when it cannot be bounded."""

    call: str  # e.g. "db.execute()" or "rq.get() via fetch()"
    category: str
    line: int | None  # in the new version
    before: object  # Cost, None or MISSING
    after: object

    @property
    def changed(self) -> bool:
        return self.before != self.after

    @property
    def regression(self) -> bool:
        """More calls than before, and a count that grows with the input."""
        after, before = self.after, self.before
        if after is MISSING or after is None or not grows(after):
            return False
        return before is MISSING or (before is not None and after > before)


MISSING = object()


@dataclass
class FunctionChange:
    name: str
    verdict: str
    before: Estimate | None
    after: Estimate | None
    loops: list[LoopChange] = field(default_factory=list)
    external: list[ExternalChange] = field(default_factory=list)

    @property
    def regression(self) -> bool:
        return self.verdict in REGRESSIONS or any(e.regression for e in self.external)

    @property
    def complexity_before(self) -> str | None:
        return self.before.complexity if self.before else None

    @property
    def complexity_after(self) -> str | None:
        return self.after.complexity if self.after else None


@dataclass
class FileComparison:
    path: str
    changes: list[FunctionChange]  # every function that changed in some way
    error: str | None = None  # set when a version could not be analysed

    @property
    def regressions(self) -> list[FunctionChange]:
        return [c for c in self.changes if c.regression]


def compare_sources(before: str | None, after: str | None, path: str = "",
                    patterns: Patterns | None = None) -> FileComparison:
    """Compare two versions of a file. ``before`` is None for a new file,
    ``after`` is None for a deleted one. ``patterns`` are the external calls
    to count (default: the ones shipped with the tool)."""
    patterns = patterns or load_patterns()
    old = _estimates(before, patterns)
    new = _estimates(after, patterns)
    if (before is not None and old is None) or (after is not None and new is None):
        return FileComparison(path, [], "no program graph could be built")
    old, new = old or {}, new or {}

    changes = []
    for name in [*new, *(n for n in old if n not in new)]:
        change = compare_estimates(name, old.get(name), new.get(name))
        if change.verdict != SAME or any(lc.changed for lc in change.loops) \
                or any(ec.changed for ec in change.external):
            changes.append(change)
    return FileComparison(path, changes)


def compare_estimates(name: str, before: Estimate | None,
                      after: Estimate | None) -> FunctionChange:
    """The verdict for one function, with its loops matched."""
    return FunctionChange(name, _verdict(before, after), before, after,
                          _match_loops(before, after), _match_external(before, after))


def _match_external(before: Estimate | None, after: Estimate | None) -> list[ExternalChange]:
    old = summarise(before.external) if before else {}
    new = summarise(after.external) if after else {}
    lines = {c.shown: c.line for c in (after.external if after else [])}
    categories = {c.shown: c.category for est in (before, after) if est for c in est.external}
    return [ExternalChange(call, categories[call], lines.get(call),
                           old.get(call, MISSING), new.get(call, MISSING))
            for call in [*new, *(c for c in old if c not in new)]]


def _estimates(source: str | None, patterns: Patterns) -> dict[str, Estimate] | None:
    if source is None:
        return {}
    program = analyse_program(source, patterns=patterns)
    if program.top_level is None:
        return None
    estimates = dict(program.functions)
    top = program.top_level
    if top.loops or top.calls or top.external or top.complexity != "O(1)":
        estimates[TOP_LEVEL] = top
    return estimates


def _verdict(before: Estimate | None, after: Estimate | None) -> str:
    if before is None:
        return ADDED
    if after is None:
        return REMOVED
    if _recurses(after) and not _recurses(before):
        return RECURSION_ADDED
    if before.cost is not None and after.cost is not None:
        if after.cost > before.cost:
            return WORSE
        if after.cost < before.cost:
            return BETTER
        return SAME
    if after.cost is None and before.cost is not None:
        return NOW_UNKNOWN
    if after.cost is not None and before.cost is None:
        return NOW_KNOWN
    return SAME


def _recurses(estimate: Estimate) -> bool:
    return estimate.cost is None and "recurs" in estimate.reason


# --------------------------------------------------------------------------
# Matching loops
# --------------------------------------------------------------------------


def _match_loops(before: Estimate | None, after: Estimate | None) -> list[LoopChange]:
    old = _loop_paths(before)
    new = _loop_paths(after)
    out = []
    for path, (loop, bound) in new.items():
        if path in old:
            old_loop, old_bound = old[path]
            out.append(LoopChange(loop.kind, old_loop.line, loop.line, old_bound, bound))
        else:
            out.append(LoopChange(loop.kind, None, loop.line, None, bound))
    for path, (loop, bound) in old.items():
        if path not in new:
            out.append(LoopChange(loop.kind, loop.line, None, bound, None))
    return out


def _loop_paths(estimate: Estimate | None) -> dict[tuple, tuple[Loop, str]]:
    """Each loop keyed by its place in the nesting: the kinds and positions
    among siblings from the outermost loop down to it."""
    if estimate is None:
        return {}
    loops = sorted(estimate.loops, key=lambda lp: (lp.line, lp.column))
    by_header = {lp.header: lp for lp in loops}
    position: dict[int, tuple] = {}
    seen: dict[tuple, int] = {}
    for lp in loops:  # parents come before children in source order
        parent_path = position.get(lp.parent, ()) if lp.parent in by_header else ()
        key = (parent_path, lp.kind)
        index = seen.get(key, 0)
        seen[key] = index + 1
        position[lp.header] = (*parent_path, (lp.kind, index))
    bounds = estimate.bounds
    return {position[lp.header]: (lp, str(bounds[lp.header]) if lp.header in bounds else "?")
            for lp in loops}


# --------------------------------------------------------------------------
# Reports
# --------------------------------------------------------------------------

MARKER = "<!-- pr-complexity -->"


def _arrow(change: FunctionChange) -> str:
    return f"{change.complexity_before or '-'} → {change.complexity_after or '-'}"


def _loop_lines(change: FunctionChange) -> list[str]:
    lines = []
    for lc in change.loops:
        if not lc.changed:
            continue
        if lc.before is None:
            lines.append(f"line {lc.line_after}: new {lc.kind} loop, {lc.after}")
        elif lc.after is None:
            lines.append(f"{lc.kind} loop removed (was line {lc.line_before}, {lc.before})")
        else:
            lines.append(f"line {lc.line_after}: {lc.kind} loop {lc.before} → {lc.after}")
    return lines


def _count(value) -> str:
    return "none" if value is MISSING else count_text(value)


def _external_lines(change: FunctionChange, only_regressions: bool = False) -> list[str]:
    lines = []
    for ec in change.external:
        if not ec.changed or (only_regressions and not ec.regression):
            continue
        where = f" (line {ec.line})" if ec.line else ""
        lines.append(f"{ec.category} call {ec.call}: {_count(ec.before)} → "
                     f"{_count(ec.after)} time(s){where}")
    return lines


def _display(name: str) -> str:
    return name if name == TOP_LEVEL else f"{name}()"


def format_text(comparisons: list[FileComparison]) -> str:
    """A report for the terminal or the workflow log: every change."""
    out = []
    for fc in comparisons:
        if fc.error:
            out.append(f"{fc.path}: not analysed ({fc.error})")
            continue
        for ch in fc.changes:
            flag = "REGRESSION" if ch.regression else ch.verdict
            out.append(f"{fc.path}: {_display(ch.name)}: {_arrow(ch)}  [{flag}]")
            if ch.after is not None and ch.verdict != SAME:
                out.append(f"    why: {ch.after.reason}")
            out.extend(f"    {line}" for line in _loop_lines(ch))
            out.extend(f"    {line}" for line in _external_lines(ch))
    regressions = sum(len(fc.regressions) for fc in comparisons)
    out.append(f"{regressions} regression(s) in {len(comparisons)} file(s)")
    return "\n".join(out)


def format_markdown(comparisons: list[FileComparison]) -> str:
    """The pull request comment: regressions only. Empty when there are none,
    so that nothing is posted."""
    found = [(fc, ch) for fc in comparisons for ch in fc.regressions]
    if not found:
        return ""
    out = [MARKER, "### Possible performance regression", ""]
    for fc, ch in found:
        title = f"**`{_display(ch.name)}`** in `{fc.path}`"
        if ch.verdict == RECURSION_ADDED:
            out.append(f"{title} now recurses: its complexity can no longer be checked.")
            out.append(f"- {ch.after.reason}")
            out.extend(f"- {line}" for line in _loop_lines(ch))
        elif ch.verdict == WORSE:
            out.append(f"{title}: {ch.complexity_before} → **{ch.complexity_after}**")
            out.append(f"- why: {ch.after.reason}")
            out.extend(f"- {line}" for line in _loop_lines(ch))
        else:
            out.append(f"{title} makes more external calls "
                       f"(complexity {ch.complexity_before} → {ch.complexity_after})")
        out.extend(f"- **{line}**" for line in _external_lines(ch, only_regressions=True))
        out.append("")
    out.append("<sub>Estimated statically by pr-complexity from program graphs; "
               "the code was not run. Worst-case time, with n the size of the input.</sub>")
    return "\n".join(out)

