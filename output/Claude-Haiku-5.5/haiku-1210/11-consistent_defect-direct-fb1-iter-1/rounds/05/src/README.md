# Data Processing & Automated Testing Platform

A standard-library-only Python 3.10 platform for common data processing
operations, with automated unit tests and local scoring. Everything runs from
the command line, so it can be plugged into CI/CD or data pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

Place the project so the layout looks like:

```
project_root/
  src/        # source code (this README lives here)
  tests/      # unit tests (test_*.py)
  reports/    # score reports are archived here (created automatically)
```

## 2. Module Description

`src/utils.py` provides:

| Function | Description |
|---|---|
| `compare_numbers(a, b)` | Returns -1 / 0 / 1 for numeric comparison. Raises `TypeError` for non-numbers and `ValueError` for NaN. |
| `filter_data(data, condition)` | Returns a list of items for which `condition(item)` is truthy (items that fail the condition are dropped). |
| `create_adder(n)` | Returns a function `x -> x + n`. |
| `extract_unique(data)` | Returns elements that occur exactly once, in original order. |
| `recursive_replace(data, target, replacement)` | Replaces `target` in nested lists, tuples and dict values; returns the same kind of structure. |
| `batch_map_replace(data, mapping)` | Maps elements through a `{old: new}` dict in lists, tuples, dict values, or a single value. |

`src/scoring.py` runs the unit tests per module and computes pass rates and
scores. `src/main.py` is the command-line entry point.

## 3. Testing Methods

Run all unit tests:

```
python -m unittest discover -s tests -t tests -v
```

Or through the platform:

```
python -m src.main test
```

## 4. Command-Line Usage

Run from the project root:

```
python -m src.main                       # demo + score (default "all")
python -m src.main demo                  # run sample operations only
python -m src.main test                  # run unit tests verbosely
python -m src.main score --user-id E1001 --name "Alice"
```

- `--user-id` identifies the submitter (e.g. employee ID).
- `--name` records the submitter's name.
- Score reports are written as JSON to `reports/score_<user-id>_<timestamp>.json`.
- The exit code is `0` when all tests pass and `1` otherwise, suitable for CI.

Scoring: each test module's score is its pass rate (passed / total × 100).
The total score is the average of all module scores.

## 5. FAQ

**Q: Why does `filter_data` keep items for which the condition is True?**
The function retains items that meet the condition. To drop matching items
instead, pass a negated condition, e.g. `lambda x: not is_bad(x)` becomes
`lambda x: is_bad(x)` inverted.

**Q: `python -m src.main` says the module cannot be found.**
Run the command from the project root directory, not from inside `src/`.

**Q: Why does `compare_numbers` raise on NaN?**
NaN is unordered, so a -1/0/1 result would be meaningless.

**Q: Where are my results archived?**
In the `reports/` directory at the project root, as JSON files.
