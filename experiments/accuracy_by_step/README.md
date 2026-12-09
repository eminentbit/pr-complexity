# Accuracy as each part of the analysis is added

Dev-split accuracy of the whole analysis, built up one part at a time, so
the gain of each part can be read off. The test split stays unused.

```bash
python experiments/accuracy_by_step/steps.py > experiments/accuracy_by_step/results.json
pr-complexity codecomplex-eval --split dev    # dev_results.txt: the full tables for step 4
```

Results are the same whatever Python's hash seed is (checked on every dev
program with different `PYTHONHASHSEED` values).

## Result (dev split, 3,895 programs, 216 problems)

Accuracy / coverage / accuracy when answered, in %, with the current loop
bounds and sizes in every step:

| Step | All | No functions (2,364) | With functions (1,531) |
|---|---|---|---|
| 1. Loops only (T3.3) | 37.3 / 84.2 / 44.3 | 46.6 / 83.5 / 55.9 | 22.9 / 85.4 / 26.9 |
| 2. + built-in calls (T3.4) | 43.0 / 83.1 / 51.7 | 54.7 / 82.7 / 66.1 | 24.9 / 83.9 / 29.7 |
| 3. + reading input not costed | 43.2 / 83.1 / 51.9 | 55.4 / 82.7 / 67.0 | 24.2 / 83.9 / 28.9 |
| **4. + own functions, globals, return values** | **46.8 / 74.6 / 62.7** | **55.4 / 82.7 / 67.0** | **33.4 / 62.2 / 53.7** |
| 4, without conversions | 47.0 / 74.8 / 62.7 | 55.5 / 82.7 / 67.0 | 33.8 / 62.6 / 54.0 |
| 4, sorting only | 47.3 / 75.3 / 62.8 | 56.1 / 83.1 / 67.5 | 33.8 / 63.3 / 53.4 |

By class (step 4): O(1) 61.2, O(log n) 24.1, O(n) 59.9, O(n log n) 43.6,
O(n^2) 62.7, O(n^3) 43.8, exponential 20.9. Guessing among the 7 classes
gives about 14%.

- **Step 3.** n measures the whole input, so a linear pass over a line as
  it is read (`list(map(int, input().split()))`) is part of reading the
  input and is not costed. Sorting what is read is still costed.
- **Step 4.** A call to one of the file's own functions costs what that
  function costs (`program.py`). Functions see the sizes of the globals the
  top-level code assigns, and callers see the size of what a function
  returns. Programs with functions that used to be guessed O(1) are now
  mostly answered correctly or reported unknown.
- **Cost table.** Costing only sorting is 0.5 points more accurate overall
  and equal when answered (62.8% vs 62.7%). The full table stays the
  default: see `experiments/builtin_costs/` for why.

## Accuracy work after step 4 (9 December)

Each change was measured on the dev split as it was added (overall
accuracy, step 4):

| Change | Accuracy |
|---|---|
| Starting point | 42.4% |
| While loops: `A and B` needs one bounded part (`A or B` both); binary search in any form (`r - l > 1`, `hi > lo + 1`, midpoints such as `lo + (hi - lo) // 2`); steps the loop never changes (`lo -= val`); geometric growth (`total += 9 * 10 ** k`, k-th digit problems); scans (`while a[i] != x: i += 1`) | 44.0% |
| A container filled inside nested loops holds the product of their sizes (n^2 items for two loops over n), not "unknown" | 45.1% |
| Input helpers defined as module-level lambdas or aliases (`I = lambda: ...`, `rl = sys.stdin.readline`); `pow(x, k)` | 45.4% |
| Aliases of aliases; sizes of `combinations`, `permutations` and `product` (n^k, or exponential when k grows) | 46.2% |
| Bug: `b[i] = v` was taken as a new definition of `b` of constant size | 46.3% |
| `bisect` and `heappush`/`heappop` cost log n, `heapify` and `insort` n; a loop that takes an item from a container every iteration and adds nothing runs as many times as it holds | 46.5% |
| Container kinds: `x in xs`, `xs.remove(x)` and `xs.pop(i)` cost n when xs is known to be a list, tuple or string (constant on a set or dict, not costed when unknown) | 46.8% |
| `A and B` where a counter moves on every iteration: that part bounds the loop alone (`while i < 26 and cnt < k` is O(1)) | 46.8% |
| Bug: the name of a function whose body starts with a comment was picked by column only, so recursion detection depended on the hash seed | 46.8% |

O(log n) accuracy rose from 15.7% to 24.1% and exponential from 10.2% to
20.9% in this round.

Some new answers count as wrong only because of how CodeComplex labels
programs: `l2.remove(x)` in a loop over n (program 1779) is O(n^2) code
labelled O(n), and loops over an input line the problem statement fixes at a
few numbers are labelled constant.

## What is still unknown

Of the 988 programs given "unknown" (25.4%), most are recursion (decision
D2), work-list loops that add items as they go (graph searches), `while
True` loops, and sizes the analysis cannot trace (method calls on objects,
imported names, square roots).
