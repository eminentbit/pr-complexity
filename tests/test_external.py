"""External calls: which calls count, how many times they run, and changes (T4)."""

import json
import textwrap
from pathlib import Path

import pytest

from pr_complexity.cli import main
from pr_complexity.compare import MISSING, compare_sources, format_markdown
from pr_complexity.external import count_text, import_names, load_patterns
from pr_complexity.program import analyse_program

PAIRS = Path(__file__).resolve().parent.parent / "examples" / "pairs"


def calls(source, function=None):
    program = analyse_program(textwrap.dedent(source).lstrip())
    estimate = program.functions[function] if function else program.top_level
    return [(c.shown, c.category, count_text(c.count)) for c in estimate.external]


# --- which calls count -------------------------------------------------------------


@pytest.mark.parametrize(
    "code, expected",
    [
        ("open('f')", [("open()", "file", "1")]),
        ("Path('f').read_text()", [("Path('f').read_text()", "file", "1")]),
        ("db.execute(q)", [("db.execute()", "database", "1")]),
        ("conn.cursor().execute(q)", [("conn.cursor().execute()", "database", "1")]),
        ("User.objects.filter(id=1)", [("User.objects.filter()", "database", "1")]),
        ("requests.get(u)", [("requests.get()", "network", "1")]),
        ("subprocess.run(['ls'])", [("subprocess.run()", "subprocess", "1")]),
        ("os.system('ls')", [("os.system()", "subprocess", "1")]),
        ("print(len(xs))", []),
        ("get(u)", []),            # not imported from requests: an ordinary function
        ("execute(q)", []),        # methods need a receiver
        ("self.objects.count()", [("self.objects.count()", "database", "1")]),
    ],
)
def test_matching(code, expected):
    assert calls(f"def f(db, conn, u, q, xs):\n    {code}\n", "f") == expected


def test_imports_are_resolved():
    source = """
        import requests as rq
        from subprocess import run as sh
        from urllib.request import urlopen
        def f(u):
            rq.get(u)
            sh(["ls"])
            urlopen(u)
    """
    assert calls(source, "f") == [("rq.get()", "network", "1"), ("sh()", "subprocess", "1"),
                                  ("urlopen()", "network", "1")]


def test_import_names():
    assert import_names("import os.path\nimport numpy as np\nfrom a.b import c as d, e\n"
                        "from . import x\n") == {"np": "numpy", "d": "a.b.c", "e": "a.b.e"}


# --- how many times ----------------------------------------------------------------


def test_counts_follow_the_loops():
    source = """
        def f(rows, db):
            db.execute("BEGIN")
            for r in rows:
                db.execute("INSERT", r)
                for s in rows:
                    db.execute("CHECK", s)
            for i in range(3):
                db.execute("PING")
    """
    program = analyse_program(textwrap.dedent(source).lstrip())
    assert [(c.line, count_text(c.count)) for c in program.functions["f"].external] == [
        (2, "1"), (4, "n"), (6, "n^2"), (8, "1")]


def test_call_in_a_for_header_runs_once():
    assert calls("def f(db):\n    for row in db.execute('SELECT'):\n        print(row)\n",
                 "f") == [("db.execute()", "database", "1")]


def test_call_in_a_comprehension():
    assert calls("def f(db, ids):\n    return [db.execute('Q', i) for i in ids]\n", "f") == [
        ("db.execute()", "database", "n")]


def test_retry_loop_counts_once():
    source = """
        import requests
        def f(u):
            while True:
                try:
                    return requests.get(u)
                except IOError:
                    pass
    """
    assert calls(source, "f") == [("requests.get()", "network", "1")]


def test_unknown_loop_bound_gives_unknown_count():
    assert calls("def f(db, q):\n    while q:\n        q.append(db.execute(q.pop()))\n",
                 "f") == [("db.execute()", "database", "?")]


def test_recursive_function_gives_unknown_count():
    assert calls("def f(db, n):\n    db.execute('Q')\n    return f(db, n - 1) if n else 0\n",
                 "f") == [("db.execute()", "database", "?")]


def test_calls_through_own_functions():
    source = """
        import requests
        def fetch(u):
            return requests.get(u)
        def save(db, rows):
            for r in rows:
                db.execute("INSERT", r)
        def main(urls, db):
            for u in urls:
                save(db, fetch(u))
    """
    assert calls(source, "main") == [("db.execute() via save()", "database", "n^2"),
                                     ("requests.get() via fetch()", "network", "n")]


def test_top_level_code():
    assert calls("import sqlite3\ndb = sqlite3.connect('x')\nfor i in range(int(input())):\n"
                 "    db.execute('Q')\n") == [("sqlite3.connect()", "database", "1"),
                                              ("db.execute()", "database", "n")]


def test_custom_patterns(tmp_path):
    path = tmp_path / "patterns.json"
    path.write_text(json.dumps({"cache": {"calls": [], "methods": ["redis.get"]}}))
    patterns = load_patterns(path)
    source = ("def f(keys, db):\n    for k in keys:\n        self.redis.get(k)\n"
              "        db.execute(k)\n")
    estimate = analyse_program(source, patterns=patterns).functions["f"]
    assert [(c.shown, c.category, count_text(c.count)) for c in estimate.external] == [
        ("self.redis.get()", "cache", "n")]


# --- changes between versions ------------------------------------------------------


def changes(before, after):
    result = compare_sources(textwrap.dedent(before).lstrip(),
                             textwrap.dedent(after).lstrip(), "f.py")
    return [(c.name, ec.call, "none" if ec.before is MISSING else count_text(ec.before),
             ec.regression) for c in result.changes for ec in c.external if ec.changed]


def test_one_to_n_is_a_regression():
    assert changes("""
        def f(db, ids):
            rows = db.execute("SELECT", ids)
            for i in ids:
                print(i)
    """, """
        def f(db, ids):
            for i in ids:
                db.execute("SELECT", i)
    """) == [("f", "db.execute()", "1", True)]


def test_new_call_outside_loops_is_not_a_regression():
    assert changes("""
        def f(path):
            return 1
    """, """
        def f(path):
            open(path).close()
            return 1
    """)[0][3] is False


def test_new_call_inside_a_loop_is_a_regression():
    result = compare_sources("def f(paths):\n    for p in paths:\n        print(p)\n",
                             "def f(paths):\n    for p in paths:\n        open(p).close()\n",
                             "f.py")
    assert [c.name for c in result.regressions] == ["f"]


def test_fewer_calls_is_not_a_regression():
    before = "def f(db, ids):\n    for i in ids:\n        db.execute('Q', i)\n"
    after = "def f(db, ids):\n    db.execute('Q', ids)\n"
    result = compare_sources(before, after, "f.py")
    assert result.changes and not result.regressions


def test_regression_through_a_helper_is_reported_on_the_caller():
    before = ("def save(db, r):\n    return r\n\n"
              "def f(db, rows):\n    for r in rows:\n        save(db, r)\n")
    after = ("def save(db, r):\n    db.execute('INSERT', r)\n\n"
             "def f(db, rows):\n    for r in rows:\n        save(db, r)\n")
    result = compare_sources(before, after, "f.py")
    assert [c.name for c in result.regressions] == ["f"]  # save itself makes one call
    text = format_markdown([result])
    assert "database call db.execute() via save(): none → n time(s) (line 6)" in text


# --- the example pair from the scope document -------------------------------------


def test_attach_customers_pair():
    folder = PAIRS / "attach_customers"
    expected = json.loads((folder / "expected.json").read_text())
    result = compare_sources((folder / "before.py").read_text(),
                             (folder / "after.py").read_text(), "after.py")
    change = result.changes[0]
    assert change.complexity_after == expected["complexity"]["after"]
    external = {ec.call.rstrip("()"): (count_text(ec.before), count_text(ec.after))
                for ec in change.external}
    assert external == {name: (c["before"], c["after"])
                        for name, c in expected["external_calls"].items()}
    assert (expected["verdict"] == "regression") == change.regression


def test_loops_command_lists_external_calls(capsys):
    main(["loops", str(PAIRS / "attach_customers" / "after.py")])
    assert "line 5: database call db.execute() runs n time(s)" in capsys.readouterr().out
