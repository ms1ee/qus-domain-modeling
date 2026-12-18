# Localized Data Processing & Automated Testing Platform

A standard-library-only (Python 3.10+) toolkit for common data processing
operations, with automated unit tests and local scoring.

## Environment Setup

1. Install Python 3.10 or newer. No third-party packages are required.
2. Run all commands from the project root (the directory containing `src/` and `tests/`).

## Modules

`src/utils.py` provides the data processing functions:

| Function | Purpose |
| --- | --- |
| `compare_numbers(a, b)` | Returns -1, 0 or 1 for real numbers. |
| `filter_data(data, condition)` | Returns a new list keeping items for which `condition` is truthy. To drop matching items, negate the condition. |
| `create_adder(n)` | Returns a function `x -> x + n`. |
| `extract_unique(data)` | Returns the distinct elements in order of first occurrence (duplicates removed). |
| `recursive_replace(data, target, replacement)` | Replaces `target` in nested lists/dicts (dict values only). |
| `batch_map_replace(data, mapping)` | Applies an `old -> new` mapping to nested lists/dicts or a single value. |

`src/scoring.py` runs the test suite and computes per-module pass rates and scores.
`src/cli.py` is the command-line entry point.

## Testing Methods

Unit tests live in `tests/` as `test_*.py` files and cover normal, abnormal and
boundary scenarios. Each test module is scored as one module.

## Command-Line Usage

```
python -m src                                   # demo + tests + score (default)
python -m src demo                              # demo only
python -m src test                              # verbose unit tests only
python -m src score --json                      # score report as JSON
python -m src all --employee-id E1001 --name "Alice"
python -m src all --output-dir reports --tests-dir tests
```

Scoring: each module's score is its pass rate times 100; the total score is the
mean of module scores. Every run is archived as a JSON execution record in
`--output-dir` (default `reports/`), including the submitter's employee ID and name.

Exit code is `0` when all tests pass and `1` otherwise.

## FAQ

**Why does `python src/cli.py` fail?**
Run the package form instead: `python -m src` or `python -m src.cli`.

**Does `filter_data` keep or drop matching items?**
It keeps items for which the condition is true. Pass `lambda x: not cond(x)` to drop them.

**Why is `compare_numbers` rejecting `True`?**
Booleans are excluded from numeric checks to avoid silent mistakes.

**What does `extract_unique` return for `[1, 2, 2, 3]`?**
`[1, 2, 3]`: each distinct value once, in order of first occurrence.

**Where are the results saved?**
In `reports/execution_<id>.json` unless `--output-dir` is given.
