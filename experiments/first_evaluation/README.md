# First evaluation on CodeComplex (T3.3)

The first accuracy figure, measured once loop bounds (T3.2) are combined into
one class per function (T3.3). Dev split only; the test split stays unused
until the final evaluation.

```bash
pr-complexity codecomplex-eval --split dev --predictions dev_predictions.csv
python experiments/first_evaluation/error_causes.py dev_predictions.csv
```

`dev_results.txt` is the full output of the first command (tables and
confusion matrices); `error_causes.json` is the output of the second.

## Result (dev split, 3,895 programs, 216 problems)

| Group | Coverage | Accuracy | When answered |
|---|---|---|---|
| No functions | 77.2% | 44.0% | 57.0% |
| With functions | 82.0% | 21.4% | 26.0% |
| All | 79.1% | 35.1% | 44.4% |

Coverage is the share of programs given a class other than "unknown";
accuracy counts "unknown" as wrong. With 7 classes, guessing gives about 14%.

## Where the errors come from

Of 1,715 wrong answers, 1,388 are too low and 327 too high.

- **817: programs with functions.** Calls to the program's own functions are
  not costed yet, so the top-level code looks cheaper than it is (often O(1)).
- **236: O(n log n) programs that sort.** `sorted()` and `.sort()` count as
  one step until the built-in cost table (T3.4). O(n log n) accuracy is 0.2%.
- **335: other too-low answers.**
- **327: too high.** In the samples read by hand, most come from limits in
  the problem statement that make a loop constant (strings of at most 10
  characters, at most 6 items), and the dataset labels by those limits. The
  analysis cannot see problem statements, so these are expected to stay.

One sample showed a real bug, now fixed: a list filled by `for i in
range(1, 12)` was taken to grow with n (program 1299). That fix moved overall
accuracy from 34.7% to 35.1%.

## What this means for the plan

The two missing features account for about 1,050 of the 1,715 errors, so the
next gains come from T3.4 (built-in costs) and from costing calls to the
program's own functions.
