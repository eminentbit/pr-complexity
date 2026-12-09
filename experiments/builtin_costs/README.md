# Costs of built-in calls (T3.4)

What costing built-in calls adds on the CodeComplex dev split, and what each
part of the cost table contributes. The test split stays unused.

```bash
python experiments/builtin_costs/compare_tables.py > experiments/builtin_costs/results.json
```

## The cost table (`bounds.py`)

| Calls | Cost |
|---|---|
| `sorted(x)`, `x.sort()` | n log n in the size of x |
| `sum(x)`; `min(x)`, `max(x)`, `any(x)`, `all(x)` with one argument | n |
| Conversions: `list(x)`, `set(x)`, `tuple(x)`, `dict(x)`, `Counter(x)`, ... | n |
| Methods: `.index`, `.count`, `.insert`, `.copy`; `.join(x)`, `.extend(x)` | n |

Only calls whose cost does not depend on the receiver's type are costed.
`x in xs`, `xs.remove(x)` and `xs.pop(i)` are constant time on sets and
dicts but linear on lists, so they are left out until types are tracked.
A call runs as often as the loop that runs it: once per iteration in a loop
body or a while condition, once in total in a for loop's iterable. A result
unpacked into names (`a, b = list(...)`) has a constant size and costs
nothing.

## Result (dev split, 3,895 programs)

Accuracy / coverage, in %:

| Variant | All | No functions | With functions | O(n log n) | O(1) |
|---|---|---|---|---|---|
| No call costs (T3.3) | 35.1 / 79.1 | 44.0 / 77.2 | 21.4 / 82.0 | 0.2 | 69.8 |
| **Full table (default)** | **39.3 / 77.4** | **49.7 / 75.6** | **23.3 / 80.3** | **34.5** | **65.7** |
| Without conversions | 39.6 / 77.7 | 50.5 / 75.8 | 22.7 / 80.6 | 36.5 | 67.4 |
| Sorting only | 40.4 / 78.9 | 51.8 / 77.1 | 22.8 / 81.8 | 37.0 | 69.0 |

With the full table, accuracy when an answer is given rises from 44.4% to
50.7%. Sorting gives almost all of the gain: O(n log n) accuracy goes from
0.2% to about 35%.

## Why the full table is the default, though sorting only scores higher

The linear calls lose about 1 point on CodeComplex. In the programs they get
wrong, the cause is mostly how the dataset counts input. Every value read
with `input()` is taken as size n, but many programs read lines of fixed
length: `sum(map(int, input().split()))` over a line of 4 scores, or a list
of exactly 14 numbers, is labelled constant time. Where the code itself
shows the length (unpacking into names), the analysis now uses it; where
only the problem statement does, it cannot.

The tool's purpose is to catch regressions in pull requests, and a linear
call added inside a loop (`xs.index(x)` or `sum(xs)` per item) is one of the
commonest ways code becomes quadratic. A sorting-only table would miss it.
So the default keeps every call whose cost is certain from the code, and
this table records what that costs in dataset accuracy.

Before the unpacking rule, the full table scored 38.6%.

These figures are for the top-level code alone, as of T3.4. For the
analysis with later parts added (input reading, own functions), see
`experiments/accuracy_by_step/`.
