# External calls in CodeComplex: a check for false matches (T4)

```bash
cd experiments/external_calls && python codecomplex_matches.py > results.json
```

CodeComplex programs are competitive-programming solutions: they read input
and print output, and never use a database, a network or a subprocess. Any
call of those kinds found in them would be a false match, most likely from
a method pattern matched by name only (`execute`, `recv`, `sendall`). All
4,900 programs are scanned; no labels are used, so the test split is not
looked at.

## Result

| Category | Programs with a match | Calls |
|---|---|---|
| file | 133 | 280 (`open` 279, `os.listdir` 1) |
| database | 0 | 0 |
| network | 0 | 0 |
| subprocess | 0 | 0 |

No database, network or subprocess call was matched in 4,900 programs, so
the method patterns produced no false matches here. The `open` calls are
real file access: the most common arguments are `'input.txt', 'r'` and
`'output.txt', 'w'`, from problems that read and write files instead of
standard input.

This is a weak check of false alarms, because competition code rarely
contains methods with names like `execute`. The synthetic before/after
pairs (T6) are where false alarms are measured properly (RQ3).
