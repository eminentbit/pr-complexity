# Synthetic dataset (T6)

Python functions and before/after pairs whose answers are known from how
they were built (scope, section 7.1). Built by
`src/pr_complexity/datasets/synthetic.py`; the module's docstring gives
every building block and its cost.

```bash
pr-complexity synthetic-generate        # rebuilds these files exactly (seed 2026)
pr-complexity synthetic-eval            # scores the analysis on them
```

A test (`tests/test_synthetic.py`) regenerates the dataset and checks it
matches these files byte for byte.

## Files

| File | Contents |
|---|---|
| `functions.jsonl` | 1,000 functions: `id`, `name`, `family` (loops or recursion), `source`, `complexity`, `external_calls` (how many times `db.execute` can run), and `structure` or `shape` |
| `pairs.jsonl` | 500 pairs standing for pull requests: `id`, `mutation` (the change made), `label` (regression, improvement or no change), `before`, `after`, and both versions' `complexity` and `external_calls` |
| `handcheck.md` | 70 functions and 30 pairs drawn at random, with their code and labels, to check by hand |
| `handcheck.csv` | One row per sampled item, to record whether its label is right |

## How it is built

- **Functions** are up to three blocks in sequence; a block is up to three
  nested loops with one piece of work inside. Loops: over a parameter (n),
  `range(n)` (n), a counter stepping by 1 (n), a constant range (1), a
  halving or doubling counter (log n), subsets `range(1 << n)` (2^n). Work:
  arithmetic (1), `sorted(xs)` (n log n), membership in the list `xs` (n),
  membership in a set built once (1, after an O(n) `set(xs)`), and a
  database call `db.execute(...)` (1, counted as an external call).
- A function costs as much as its most expensive block. 130 functions per
  class, O(1) to exponential, plus 30 of each recursion shape in the scope:
  one call on n − 1 (O(n)), two calls on n/2 with a linear merge
  (O(n log n)) and two calls on n − 1 (exponential).
- **Noise** that does not change the worst case: early returns for an empty
  input, helper variables, extra branches and comments.
- **Pairs:** 200 regressions (a loop nested deeper, a constant range made
  to grow, a halving counter made to count, a set lookup made a list scan,
  sorting moved into a loop, a database call moved into a loop), 100
  improvements (the same changes run backwards) and 200 no-change edits
  (renamed variables, edited comments, reordered blocks, added constant-time
  code or a constant loop). Each label is worked out from the two versions'
  costs: a **regression** is a higher cost, or a database call that can run
  more times with a count that grows with n (either is enough).
- Pair costs may have no class of their own, such as n^2 log n, and are
  then written out.

## Limits

- Only constructs the analysis supports are used, so the dataset checks
  that the rules are implemented correctly on them. It does not measure
  how well the analysis does on real code; CodeComplex and the realistic
  pull requests (scope 7.2 and 7.4) do that.
- The generator and the analysis were written by the same author, so a
  shared misunderstanding could make both agree on a wrong answer. The
  hand-check of 100 labels by a person is the guard against this.
