# Results on the synthetic dataset (T6)

```bash
pr-complexity synthetic-eval --output experiments/synthetic/results.json > experiments/synthetic/summary.txt
```

`summary.txt` is the printed summary; `results.json` adds the confusion
matrix, scores by change, and every row (each function's prediction and
reason, each pair's verdicts).

## Result (12 December)

| Measure | Result | Scope target (7.5) |
|---|---|---|
| Loop functions, accuracy (910, seven classes) | 100% | |
| Recursive functions (90) | 0% (reported unknown, decision D2) | |
| All functions | 91.0% | |
| `db.execute` counts right | 209 of 209 | |
| Regressions detected (200) | 100% | at least 90% |
| False alarms on no-change pairs (200) | 0% | at most 5% |
| Precision | 100% | |
| Improvements flagged (100) | 0% | |

## How to read this

The functions use only constructs the analysis supports, so these scores
show that its rules are implemented correctly on those constructs, and
that its verdicts follow the scope's rule for pull requests. They are not
a measure of how well it does on real code: on CodeComplex, the same
analysis is right on 47.2% of the dev split. The gap is itself a finding
(RQ2): real code is dominated by constructs outside the supported set.

The one systematic miss is recursion: all 90 recursive functions are
unknown, by decision D2, which costs 9 points here.

Two bugs found while building the dataset were in the generator, not the
analysis: a pair rule that let a lower class hide an increase in database
calls (the scope's rule makes either one a regression), and a mutation
that replaced a database call with `sorted`, making two changes at once.
Both are fixed and tested.

The generator and the analysis share an author, so labels are to be
hand-checked by a person (100 items, `synthetic/handcheck.md`) before these
results are reported.
