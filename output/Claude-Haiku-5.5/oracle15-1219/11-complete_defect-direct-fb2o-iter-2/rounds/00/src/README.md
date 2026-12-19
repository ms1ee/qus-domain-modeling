# Data Processing and Automated Testing Platform

## Environment Setup

- Python 3.10 or newer.
- No third-party packages are required (standard library only).

## Module Description

The `utils` package (`src/utils/`) provides:

- `compare_numbers(a, b)`: returns -1, 0 or 1.
- `filter_data(data, condition)`: returns the items for which `condition` is truthy.
- `create_adder(n)`: returns a function `x -> x + n`.
- `extract_unique(data)`: removes duplicates while preserving first-occurrence order.
- `recursive_replace(data, target, replacement)`: replaces `target` in nested lists, tuples and dict values.
- `batch_map_replace(data, mapping)`: replaces elements found in `mapping` in nested structures.

## Testing

Unit tests live in the `tests/` directory at the project root, one file per module
(`test_comparator.py`, `test_filters.py`, `test_adders.py`, `test_unique.py`,
`test_replacer.py`, `test_mapper.py`).

## Command-Line Usage

Run everything from the project root:

```
python src/main.py all --employee-id E001 --name "Alice"
python src/main.py demo
python src/main.py test
python src/main.py score --employee-id E001 --name "Alice" --output reports/score.json
```

- `all`: demo, unit tests and scoring.
- `demo`: prints example results for each function.
- `test`: runs all unit tests (non-zero exit code on failure).
- `score`: prints per-module pass rates and total score; optionally writes a JSON report.
- `--employee-id` and `--name` attach identity to the report.

## FAQ

- **Tests not found?** Make sure you run commands from the project root and that `tests/` exists.
- **Why is a module scored 0?** Its test file is missing or all its tests failed.
- **Can I use Python 3.9?** The project targets Python 3.10.
