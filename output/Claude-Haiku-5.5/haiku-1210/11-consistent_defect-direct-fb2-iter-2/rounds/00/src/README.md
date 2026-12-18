# Data Processing & Automated Testing Platform

## Environment Setup

- Python 3.10 or newer. No third-party packages are required (standard library only).

## Module Description

`src/utils` provides:

- `compare_numbers(a, b)` – returns -1, 0 or 1 for real numbers (TypeError for non-numbers, ValueError for NaN).
- `filter_data(data, condition)` – returns a new list with the items for which `condition` is truthy.
- `create_adder(n)` – returns a function `x -> x + n`.
- `extract_unique(data)` – returns elements occurring exactly once, in original order.
- `recursive_replace(data, target, replacement)` – replaces `target` at any depth in lists, tuples and dict values; returns the same kind.
- `batch_map_replace(data, mapping)` – replaces each element found as a key of `mapping` with its value, at any depth; returns the same kind.

`src/scoring.py` runs the test suite in `tests/`, computes per-module pass rates and a total score, and archives a JSON report in `reports/`.

`src/main.py` is the command-line entry point.

## Testing Methods

Tests live in `tests/` as `test_<module>.py` files using `unittest`.

## Command-Line Usage

```
python src/main.py --user-id E1001 --user-name "Alice"
python src/main.py --demo --user-id E1001 --user-name "Alice" --no-archive
python src/main.py --report-dir ./my_reports
```

The process exits with code 0 when all tests pass and 1 otherwise, so it can be used in CI/CD pipelines.

## FAQ

- **Where are reports stored?** In `reports/` by default; use `--report-dir` to change it or `--no-archive` to skip saving.
- **Why does `filter_data` keep matching items?** It follows the standard filter semantics: items for which the condition returns true are retained. To drop matching items, negate the condition, e.g. `filter_data(data, lambda x: not is_bad(x))`.
- **Is the input modified?** No; all functions return new objects.
