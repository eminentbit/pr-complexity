# pr-complexity

Static detection of complexity regressions in Python pull requests using
program graphs. University of Hertfordshire final year project (Daryl Ejoh,
supervisor Daniel Barry).

For each function a pull request changes, the tool will compare the new version
with the version after the previous merged pull request, estimate the
time-complexity class and the number of file, database and network calls of
both, and comment on the pull request only when the change makes things worse.
The code is never run.

## Status

| Part | Status |
|---|---|
| Program graphs (code_graph, pinned) behind our own interface | Done |
| Splitting files into functions and methods | Done |
| Command line: list functions, summarise and export graphs | Done |
| Top-level script code wrapped into a function for analysis | Done |
| CodeComplex dataset: download, loader, statistics | Done |
| Dev/test split and evaluation command | Done |
| Tests and CI (Linux, Windows, macOS) | Done |
| Loop detection: for/while from control flow, comprehensions, nesting (T3.1) | Done |
| Loop bounds: n, log n, constant, 2^n or unknown, traced through data flow (T3.2) | Done |
| Nesting and sequence rules, one class per function; retry loops skipped, recursion reported (T3.3) | Done: 35.1% accuracy on the dev split, see `experiments/first_evaluation/` |
| Built-in call costs: sorting n log n, linear calls and methods (T3.4) | Done: 39.3% accuracy (50.7% when answered) on the dev split, see `experiments/builtin_costs/` |
| Calls to the file's own functions, globals and return values; reading input not costed | Done |
| Accuracy work: more while-loop rules, container kinds (`in`, `.remove`, `.pop`), bisect/heapq, itertools | Done: 46.8% accuracy (62.7% when answered) on the dev split, see `experiments/accuracy_by_step/` |
| Loop coverage: division, harmonic steps, `while True` exits, marking, emptied containers, `self.m()` calls | Done: 85.8% of loops bounded (while loops 45.2%), 47.2% accuracy |
| Comparison with the previous version, pull request comment (T5) | Done: `pr-complexity compare` / `diff`, GitHub Action (`action.yml`) |
| External-call counting: file, database, network, subprocess; through own functions (T4) | Done: no false matches in CodeComplex, see `experiments/external_calls/` |
| Synthetic dataset of functions and before/after pairs (T6) | Done: `synthetic/` (1,000 functions, 500 pairs, seed 2026); hand-check of 100 labels pending |
| Evaluation against existing tools and the loop-depth baseline (T7) | Next |

## Setup

Requires **Python 3.12** (3.10 and 3.11 also work). Python 3.13 is not supported
yet because the prebuilt grammar package has no 3.13 wheels.

```bash
python3.12 -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements-dev.lock
pip install -e . --no-deps
pytest
```

With uv instead: `uv venv -p 3.12`, then `uv pip install` the same two lines.
Check `.venv/pyvenv.cfg` if imports fail: a venv made with macOS's built-in
Python 3.9 installs nothing useful.

No C compiler, git or network access is needed at run time.

## Evaluation data (CodeComplex)

4,900 Python solutions labelled with their time complexity, from
[sybaik1/CodeComplex-Data](https://github.com/sybaik1/CodeComplex-Data) at a
pinned commit. The repository states no licence, so the data is downloaded
into `data/` (git-ignored) rather than committed:

```bash
python scripts/fetch_codecomplex.py   # downloads and checks the SHA-256
pr-complexity codecomplex-stats       # programs per class, graph failures
pr-complexity codecomplex-eval        # accuracy on the dev split
pytest -m "not dataset"               # skip the ~30 s whole-dataset tests
```

The programs are split into **dev** (3,895 programs, 216 problems) for
developing and tuning the analysis and **test** (1,005 programs, 61
problems) for final results only (`codecomplex-eval --split test`). All
programs for one problem are on the same side, because most problems have a
single label. Each label's share is the same on both sides, overall and
within the "no functions" and "with functions" groups (see
`assign_splits`). `codecomplex-eval` reports coverage (answers other than
"unknown"), accuracy, accuracy averaged per problem (problems range from 1 to
138 programs) and confusion matrices; `--predictions out.csv` saves one row
per program.

Every program does its work at the top level, so it is analysed as
`wrap_module(src)` (top-level code as one function, line N → line N + 1)
plus each function from `split_functions(src)`.

## Usage

```bash
pr-complexity functions examples/single/merge_sort.py
pr-complexity graph examples/single/for_parameter.py --dot total.dot --no-syntax
pr-complexity loops examples/single/nested_loops.py
dot -Tpng total.dot -o total.png     # needs Graphviz
```

### Checking a change

```bash
pr-complexity compare before.py after.py          # two versions of a file
pr-complexity diff origin/main                    # your working tree against main
pr-complexity diff origin/main HEAD --format markdown --fail-on-regression
```

`diff` compares every Python file changed since the merge base of the two
revisions, so changes merged into the target branch after the pull request
started are not counted. Each function is matched by name with its old
version. A function is a **regression** when its complexity class is higher
than before, or when it now recurses where it did not (recursion is
detected, not estimated: decision D2). Improvements, new and removed
functions and functions that became unknown are listed in the text report
but are not regressions. For each changed function the loops are matched
between the versions, so the report shows each loop's bound before and
after:

```
orders.py: find_duplicates(): O(n) → O(n^2)  [REGRESSION]
    why: for at line 3 (O(n)) > in at line 4 (O(n))
```

`--format markdown` prints the pull request comment: regressions only, and
nothing at all when there are none.

### External calls

File, database, network and subprocess calls take far longer than
ordinary code, so the tool also counts how many times each can run: the
product of the bounds of the loops around it, as a function of n. A change
that keeps a function O(n) but moves a query into the loop is still a
regression:

```
$ pr-complexity compare examples/pairs/attach_customers/{before,after}.py
attach_customers(): unknown → O(n)  [REGRESSION]
    database call db.execute(): 1 → n time(s) (line 5)
```

Calls made through the file's own functions are counted too (a helper that
runs one query, called in a loop over n, makes n queries). A call inside a
retry loop counts once; inside a recursive function or a loop with no known
bound, its count is unknown. A new call that runs once is not a regression;
a new call inside a loop is. `pr-complexity loops FILE` lists each
function's external calls with their counts.

The patterns are in `src/pr_complexity/external_calls.json`: full names,
matched after imports are resolved (`requests.get`, `subprocess.run`,
`open`), and method names matched on any receiver (`execute`,
`objects.filter`, `read_text`). Use `--external-calls FILE` (or the
`external-calls` input of the Action) to count your own, such as a cache
client. Method names are matched by name only, so a method called `execute`
on something that is not a database is a false alarm.

### Synthetic dataset

```bash
pr-complexity synthetic-generate      # rebuilds synthetic/ exactly (seed 2026)
pr-complexity synthetic-eval          # accuracy per class; detection and false-alarm rates
```

1,000 functions and 500 before/after pairs whose answers are known from
how they were built (see `synthetic/README.md`). On it the analysis is
right on all 910 loop-built functions and every database-call count,
detects all 200 regressions and raises no false alarm on the 200
no-change pairs; the 90 recursive functions are unknown (decision D2).
The dataset only uses supported constructs, so this checks the rules are
implemented correctly; CodeComplex measures real code.

### On pull requests (GitHub Actions)

```yaml
# .github/workflows/pr-complexity.yml
on:
  pull_request:
    paths: ["**.py"]
permissions:
  contents: read
  pull-requests: write
jobs:
  complexity:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0
      - uses: eminentbit/pr-complexity@main
        # with:
        #   fail-on-regression: "true"   # also fail the check
```

The action comments only when a function got worse, keeps a single comment
per pull request up to date (it says so when a later commit removes the
regression), and writes the full report to the job summary. On pull
requests from forks the token is read-only, so the comment is skipped and
only the summary is written. This repository runs it on its own pull
requests (`.github/workflows/pr-complexity.yml`).

Container operations whose cost depends on the type, such as `x in xs`,
are costed only when the kind of `xs` is known: built in the function, a
slice, or a parameter with a type hint (`xs: list[int]`). Without one,
`x in xs` could be a set lookup, so it is not counted.

In Python:

```python
from pr_complexity.graphs import build_graph, split_functions

graph = build_graph("def f(xs):\n    for x in xs:\n        print(x)\n")
graph.find("for_statement")          # loop nodes
graph.edge_counts()                  # Counter of edge kinds
```

## Layout

```
src/pr_complexity/   the tool
  graphs.py          the only module that talks to the graph library
  loops.py           finds loops: natural loops in the control flow, plus comprehensions
  bounds.py          how many times each loop can run, sizes, and costs of built-in calls
  analysis.py        one complexity class per function, with the reason
  program.py         whole files: calls between functions, globals, return values
  external.py        external calls (file, database, network, subprocess) and their counts
  external_calls.json  the patterns external.py matches
  datasets/synthetic.py  the synthetic dataset generator (T6)
  synthetic_eval.py  scores on the synthetic dataset
  compare.py         two versions of a file, function by function; reports
  revisions.py       the files a pull request changes, read from git
  evaluation.py      scoring predictions: accuracy, coverage, confusion matrices
  cli.py             command line
  datasets/          evaluation datasets (CodeComplex loader and statistics)
scripts/             fetch_codecomplex.py
data/                downloaded datasets (git-ignored)
vendor/code_graph/   pinned copy of code_graph (see vendor/VENDORED.md)
examples/single/     labelled functions; first line is "# expected: <class>"
examples/pairs/      before/after pairs with expected.json
tests/               pytest suite
action.yml           the GitHub Action (runs `pr-complexity diff`, comments on the pull request)
synthetic/           the generated synthetic dataset and the hand-check sample
```

## Decisions

- [D1: graph library](docs/d1-graph-library-decision.md): keep code_graph; Scalpel was compared and not adopted.
- [D2: recursion](docs/d2-recursion-decision.md): detect recursion and report "unknown (recursive)"; do not estimate it.

## Pinned versions and why

| Package | Version | Reason |
|---|---|---|
| code_graph | commit `b03efd8` (Dec 2022), vendored | Not on PyPI; a pip install from GitHub misses its sub-packages |
| tree_sitter | 0.21.3 | code_graph's helpers use the API that was removed in 0.22 |
| tree_sitter_languages | 1.10.2 | Prebuilt grammars for 0.21; avoids cloning and compiling grammars |
| code_ast / code_tokenize | 0.1.2 / 0.2.1 | code_graph's helper packages |

The prebuilt Python grammar was checked against one compiled from
tree-sitter-python `v0.20.4`: the seven examples gave identical graphs.
Exact versions of everything are in `requirements.lock` and
`requirements-dev.lock`.

## Graph edges

| Kind | Meaning | Direction |
|---|---|---|
| `child`, `sibling`, `next_token` | Syntax tree and token order | parent → child |
| `controlflow`, `return_from` | What can run next | statement → next statement |
| `last_may_write`, `next_may_use`, `occurrence_of` | Data flow | write → read |

A loop shows up as a cycle of `controlflow` edges through its `for_statement`
or `while_statement` node.
