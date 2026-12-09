# Accuracy as each part of the analysis is added

Dev-split accuracy of the whole analysis, built up one part at a time, so
the gain of each part can be read off. The test split stays unused.

```bash
python experiments/accuracy_by_step/steps.py > experiments/accuracy_by_step/results.json
pr-complexity codecomplex-eval --split dev    # dev_results.txt: the full tables for step 4
```

## Result (dev split, 3,895 programs, 216 problems)

Accuracy / coverage / accuracy when answered, in %:

| Step | All | No functions (2,364) | With functions (1,531) |
|---|---|---|---|
| 1. Loops only (T3.3) | 35.1 / 79.1 / 44.4 | 44.0 / 77.2 / 57.0 | 21.4 / 82.0 / 26.0 |
| 2. + built-in calls (T3.4) | 39.3 / 77.4 / 50.7 | 49.7 / 75.6 / 65.7 | 23.3 / 80.3 / 29.0 |
| 3. + reading input not costed | 39.5 / 77.4 / 51.0 | 50.5 / 75.6 / 66.8 | 22.5 / 80.3 / 28.1 |
| **4. + own functions, globals, return values** | **42.4 / 67.8 / 62.6** | **50.5 / 75.6 / 66.8** | **29.9 / 55.6 / 53.8** |
| 4, without conversions | 42.5 / 68.0 / 62.6 | 50.6 / 75.8 / 66.7 | 30.1 / 55.9 / 53.9 |
| 4, sorting only | 43.3 / 69.1 / 62.7 | 51.8 / 77.1 / 67.2 | 30.2 / 56.7 / 53.3 |

Guessing among the 7 classes gives about 14%.

- **Step 3.** n measures the whole input, so a linear pass over a line as
  it is read (`list(map(int, input().split()))`) is part of reading the
  input and is not costed. Without this rule, reading n lines of pairs in a
  loop came out O(n^2). Sorting what is read is still costed.
- **Step 4.** A call to one of the file's own functions costs what that
  function costs (`program.py`). Functions also see the sizes of the
  globals the top-level code assigns, and callers see the size of what a
  function returns. Programs with functions that used to be guessed O(1)
  are now mostly answered correctly or reported unknown: accuracy when
  answered rises from 28% to 54%, and coverage falls from 80% to 56%.
- **Cost table.** With the whole analysis, costing only sorting is 0.9
  points more accurate overall but equal when answered (62.7% vs 62.6%).
  The full table stays the default: see `experiments/builtin_costs/` for why.

## What is still unknown in programs with functions

Of the 680 programs with functions given "unknown", the main causes are:

| Cause | Programs |
|---|---|
| Recursion (D2: detected, not estimated) | 151 |
| Size of an expression unknown (e.g. method calls, `x ** 0.5`) | 146 |
| Size of a name unknown (imports, attributes, values of unknown calls) | 87 |
| While loops the rules do not cover | about 280 |
