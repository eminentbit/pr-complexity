"""Comparing two versions of a file, and of a git branch (T5)."""

import subprocess
import textwrap

import pytest

from pr_complexity.cli import main
from pr_complexity.compare import (
    ADDED,
    BETTER,
    MARKER,
    NOW_KNOWN,
    NOW_UNKNOWN,
    RECURSION_ADDED,
    REMOVED,
    WORSE,
    compare_sources,
    format_markdown,
    format_text,
)
from pr_complexity.revisions import changed_python_files, compare_revisions


def src(code):
    return textwrap.dedent(code).lstrip()


BEFORE = src("""
    def find_duplicates(orders: list):
        seen = set()
        dups = []
        for o in orders:
            if o in seen:
                dups.append(o)
            seen.add(o)
        return dups

    def total(xs):
        return sum(xs)
""")

AFTER = src("""
    def find_duplicates(orders: list):
        dups = []
        for i, o in enumerate(orders):
            if o in orders[:i]:
                dups.append(o)
        return dups

    def total(xs):
        return sum(xs)
""")


def verdicts(before, after):
    return {c.name: c.verdict for c in compare_sources(src(before), src(after), "f.py").changes}


# --- verdicts ----------------------------------------------------------------------


def test_worse_class_is_a_regression():
    result = compare_sources(BEFORE, AFTER, "orders.py")
    assert [(c.name, c.verdict) for c in result.changes] == [("find_duplicates", WORSE)]
    change = result.regressions[0]
    assert (change.complexity_before, change.complexity_after) == ("O(n)", "O(n^2)")


def test_unchanged_functions_are_not_reported():
    assert compare_sources(BEFORE, BEFORE, "orders.py").changes == []


def test_editing_without_changing_the_class_is_silent():
    assert verdicts("""
        def f(xs):
            for x in xs:
                print(x)
    """, """
        def f(items):
            # renamed and commented, still one pass
            for item in items:
                print(item, end="")
    """) == {}


def test_better_class_is_not_a_regression():
    assert verdicts("""
        def f(xs):
            for a in xs:
                for b in xs:
                    print(a, b)
    """, """
        def f(xs):
            for a in xs:
                print(a)
    """) == {"f": BETTER}


def test_added_recursion_is_a_regression():
    assert verdicts("""
        def f(n):
            for i in range(n):
                print(i)
    """, """
        def f(n):
            if n:
                print(n)
                f(n - 1)
    """) == {"f": RECURSION_ADDED}


def test_recursion_added_through_a_call_is_a_regression():
    assert verdicts("""
        def walk(n):
            return n
        def f(n):
            return walk(n)
    """, """
        def walk(n):
            return walk(n - 1) if n else 0
        def f(n):
            return walk(n)
    """) == {"walk": RECURSION_ADDED, "f": RECURSION_ADDED}


def test_recursion_kept_is_not_reported():
    code = """
        def f(n):
            return f(n - 1) if n else 0
    """
    assert verdicts(code, code + "\n# comment\n") == {}


def test_change_to_a_callee_is_reported_on_the_caller():
    assert verdicts("""
        def helper(xs):
            return xs[0]
        def f(xs):
            for x in xs:
                helper(xs)
    """, """
        def helper(xs):
            return sorted(xs)[0]
        def f(xs):
            for x in xs:
                helper(xs)
    """) == {"helper": WORSE, "f": WORSE}


def test_degrees_above_the_classes_still_compare():
    four = "for a in xs:\n    for b in xs:\n        for c in xs:\n            for d in xs:\n"
    body = "                print(a, b, c, d)"
    before = "def f(xs):\n" + textwrap.indent(four + body, "    ")
    after = "def f(xs):\n" + textwrap.indent(
        four + "                for e in xs:\n                    print(a, b, c, d, e)", "    ")
    result = compare_sources(before, after, "f.py").changes
    assert [(c.verdict, c.complexity_before, c.complexity_after) for c in result] == [
        (WORSE, "unknown", "unknown")]


def test_known_to_unknown_and_back():
    known = """
        def f(xs):
            for x in xs:
                print(x)
    """
    unknown = """
        def f(xs):
            while xs:
                xs.append(xs.pop())
    """
    assert verdicts(known, unknown) == {"f": NOW_UNKNOWN}
    assert verdicts(unknown, known) == {"f": NOW_KNOWN}


def test_added_and_removed_functions():
    assert verdicts("""
        def old(xs):
            return sorted(xs)
    """, """
        def new(xs):
            return sorted(xs)
    """) == {"new": ADDED, "old": REMOVED}


def test_new_and_deleted_files():
    added = compare_sources(None, BEFORE, "new.py")
    assert {c.verdict for c in added.changes} == {ADDED} and not added.regressions
    deleted = compare_sources(BEFORE, None, "gone.py")
    assert {c.verdict for c in deleted.changes} == {REMOVED}


def test_top_level_code_is_compared():
    assert verdicts("""
        n = int(input())
        for i in range(n):
            print(i)
    """, """
        n = int(input())
        for i in range(n):
            for j in range(n):
                print(i, j)
    """) == {"<top level>": WORSE}


# --- loops matched between versions ------------------------------------------------


def test_loop_changes():
    change = compare_sources(src("""
        def f(xs, n):
            for x in xs:
                print(x)
            for i in range(10):
                print(i)
    """), src("""
        def f(xs, n):
            for x in xs:
                for y in xs:
                    print(x, y)
            for i in range(n):
                print(i)
    """), "f.py").regressions[0]
    shown = [(lc.kind, lc.line_before, lc.line_after, lc.before, lc.after)
             for lc in change.loops if lc.changed]
    assert shown == [
        ("for", None, 3, None, "O(n)"),   # new inner loop
        ("for", 4, 5, "O(1)", "O(n)"),    # range(10) -> range(n)
    ]


# --- reports -----------------------------------------------------------------------


def test_markdown_lists_regressions_only():
    text = format_markdown([compare_sources(BEFORE, AFTER, "orders.py")])
    assert text.startswith(MARKER)
    assert "**`find_duplicates()`** in `orders.py`: O(n) → **O(n^2)**" in text
    assert "- why: for at line 3 (O(n)) > in at line 4 (O(n))" in text


def test_markdown_is_empty_without_regressions():
    improved = compare_sources(AFTER, BEFORE, "orders.py")
    assert improved.changes and format_markdown([improved]) == ""


def test_text_lists_every_change():
    text = format_text([compare_sources(AFTER, BEFORE, "orders.py")])
    assert "find_duplicates(): O(n^2) → O(n)  [better]" in text
    assert text.endswith("0 regression(s) in 1 file(s)")


def test_compare_command_exit_status(tmp_path, capsys):
    (tmp_path / "a.py").write_text(BEFORE)
    (tmp_path / "b.py").write_text(AFTER)
    args = ["compare", str(tmp_path / "a.py"), str(tmp_path / "b.py")]
    assert main(args) == 0
    assert main([*args, "--fail-on-regression"]) == 1
    assert main(["compare", str(tmp_path / "a.py"), str(tmp_path / "a.py"),
                 "--fail-on-regression"]) == 0
    assert "REGRESSION" in capsys.readouterr().out


# --- git ---------------------------------------------------------------------------


def git(repo, *args):
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True,
                   env={"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
                        "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t",
                        "HOME": str(repo), "PATH": "/usr/bin:/bin"})


@pytest.fixture
def repo(tmp_path):
    """main has orders.py and util.py; branch pr makes orders.py worse,
    renames util.py, adds new.py and edits a text file; main then moves on."""
    git(tmp_path, "init", "-q", "-b", "main")
    (tmp_path / "orders.py").write_text(BEFORE)
    (tmp_path / "util.py").write_text("def one(xs):\n    return xs[0]\n")
    (tmp_path / "notes.txt").write_text("hello\n")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-q", "-m", "base")
    git(tmp_path, "checkout", "-q", "-b", "pr")
    (tmp_path / "orders.py").write_text(AFTER)
    git(tmp_path, "mv", "util.py", "helpers.py")
    (tmp_path / "new.py").write_text("def g(xs):\n    return sorted(xs)\n")
    (tmp_path / "notes.txt").write_text("changed\n")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-q", "-m", "pr")
    git(tmp_path, "checkout", "-q", "main")
    (tmp_path / "later.py").write_text("import os\n\nPATH = os.getcwd()\nprint(PATH, 'later')\n")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-q", "-m", "main moves on")
    git(tmp_path, "checkout", "-q", "pr")
    return tmp_path


def test_changed_python_files(repo):
    assert sorted(changed_python_files(repo, "main", "pr"), key=str) == sorted([
        ("orders.py", "orders.py"), ("util.py", "helpers.py"), (None, "new.py"),
        ("later.py", None)], key=str)


def test_compare_revisions_uses_the_merge_base(repo):
    comparisons = {fc.path: fc for fc in compare_revisions(repo, "main", "pr")}
    # later.py was added on main after the pull request started: not the PR's change
    assert set(comparisons) == {"orders.py", "helpers.py", "new.py"}
    assert [c.name for c in comparisons["orders.py"].regressions] == ["find_duplicates"]
    assert comparisons["helpers.py"].changes == []  # renamed, unchanged


def test_compare_revisions_against_the_working_tree(repo):
    (repo / "orders.py").write_text(BEFORE)  # undo the regression, uncommitted
    comparisons = {fc.path: fc for fc in compare_revisions(repo, "main")}
    assert "orders.py" not in comparisons  # same as the merge base again
    (repo / "new.py").write_text("def g(xs):\n    return [x for x in xs if x in xs]\n")
    assert compare_revisions(repo, "main")  # uncommitted edits are read from disk


def test_diff_command(repo, tmp_path, capsys):
    out = tmp_path / "comment.md"
    status = main(["diff", "main", "pr", "--repo", str(repo), "--format", "markdown",
                   "--output", str(out), "--fail-on-regression"])
    assert status == 1
    assert "find_duplicates()" in out.read_text()
    assert main(["diff", "no-such-branch", "--repo", str(repo)]) == 2
