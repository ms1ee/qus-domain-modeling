# Data Processing & Automated Testing Platform

## Environment Setup
- Python 3.10 or newer. No third-party packages are required (standard library only).

## Module Description
- `utils.py` – data processing functions:
  - `compare_numbers(a, b)` returns -1/0/1.
  - `filter_data(data, condition)` keeps items for which `condition` is true.
  - `drop_data(data, condition)` removes items for which `condition` is true.
  - `create_adder(n)` returns a function `x -> x + n`.
  - `extract_unique(data)` returns elements occurring exactly once, in original order.
  - `recursive_replace(data, target, replacement)` replaces matching leaves in nested lists, tuples and dict values.
  - `batch_map_replace(data, mapping)` maps leaves through a dict of old -> new values.
- `scoring.py` – runs each `tests/test_*.py` file as a module, computes pass rates and a total score, and archives a JSON report in `scores/`.
- `__main__.py` – command-line entry point.

## Testing Methods
Tests live in the `tests/` directory and use `unittest`.

## Command-Line Usage
Run from the project root:

```
python -m src demo  --employee-id E001 --name "Alice"
python -m src test
python -m src score --employee-id E001 --name "Alice"
python -m src all   --employee-id E001 --name "Alice"
```

## FAQ
- **Why does `filter_data` keep items while the spec mentions dropping them?** `filter_data` retains matching items; use `drop_data` to discard them.
- **Where are reports saved?** In `scores/`, named `<employee-id>_<timestamp>.json`.
- **Exit code?** `test` and `all` return non-zero if any test fails.
