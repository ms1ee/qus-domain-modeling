# Data Processing and Automated Testing Platform

A local, standard-library-only Python platform for common data processing
operations, automated unit testing and local scoring. It is fully driven by
the command line and suitable for CI/CD or data pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

```bash
python --version   # should print Python 3.10.x or newer
```

## 2. Project Layout

```
src/
  main.py            CLI entry point
  scoring.py         Local scoring and pass-rate reporting
  README.md          This document
  utils/
    __init__.py      Public API re-exports
    comparator.py    compare_numbers
    filtering.py     filter_data
    adder.py         create_adder
    unique.py        extract_unique
    replacement.py   recursive_replace, batch_map_replace
tests/               Unit tests (test_*.py), one group per module
reports/             Archived JSON reports (created automatically)
```

## 3. Module Description

| Function | Description |
|---|---|
| `compare_numbers(a, b)` | Returns `-1`, `0` or `1`. Raises `TypeError` for non-numbers (bool rejected) and `ValueError` for NaN. |
| `filter_data(data, condition)` | Returns a list of items for which `condition(item)` is truthy, order preserved. |
| `create_adder(n)` | Returns a function `add(x)` computing `x + n`. |
| `extract_unique(data)` | Returns unique elements in first-occurrence order; works with unhashable items. |
| `recursive_replace(data, target, replacement)` | Replaces every element equal to `target` inside nested lists, tuples and dict values. Returns the same kind of object. |
| `batch_map_replace(data, mapping)` | Replaces every element found as a key of `mapping` with its value, recursively. Returns the same kind of object. |

Notes:
- Dict keys are never modified; only dict values are processed.
- `True` and `1` are treated as different values by the replacement functions.

## 4. Running Tests

Tests live in `tests/` and use the standard `unittest` framework. Run them
from the project root:

```bash
python -m unittest discover -s tests -t tests
```

## 5. Command-Line Usage

All commands are run from the project root.

```bash
python src/main.py demo                                  # show demo of all utilities
python src/main.py test --user-id E1001 --name "Alice"   # run unit tests
python src/main.py score --user-id E1001 --name "Alice"  # run tests, print score, archive report
python src/main.py run --user-id E1001 --name "Alice"    # demo + tests + score
```

- `--user-id` (employee ID or identifier) and `--name` are stored in the
  archived JSON report under `reports/`.
- The exit code is `0` when everything passes and `1` otherwise, which makes
  the commands usable in CI pipelines.

You can also run the scorer alone:

```bash
python src/scoring.py
```

## 6. Scoring

The scorer runs every `tests/test_*.py` file, counts passed, failed, errored
and skipped tests per module, and reports:

- The pass rate for each module.
- The total number of tests and passed tests.
- The total score, computed as `passed / total * 100`.

## 7. FAQ

**Q: `ModuleNotFoundError: No module named 'utils'`**
Run the commands from the project root using `python src/main.py ...`, or
add `src/` to `PYTHONPATH`. The CLI and scorer add `src/` to `sys.path`
automatically.

**Q: Where are the reports stored?**
In `reports/`, as JSON files named `<user-id>_<timestamp>.json`.

**Q: Why does `compare_numbers` reject `True`?**
Booleans are a subclass of `int` in Python. Rejecting them avoids silent
mistakes in numeric business logic.

**Q: Does `batch_map_replace` map replacement values again?**
No. Each element is replaced at most once, so chained mappings such as
`{"a": "b", "b": "c"}` do not turn `"a"` into `"c"`.

**Q: The score is below 100. What now?**
Check the failing module in the printed table, then run
`python -m unittest discover -s tests -t tests` for detailed tracebacks.
