# Data Processing and Automated Testing Platform

## Environment Setup

- Python 3.10 or newer.
- No third-party packages are required (standard library only).

## Module Description

- `src/utils.py`
  - `compare_numbers(a, b)`: returns -1, 0 or 1; raises `TypeError` for non-numeric input and `ValueError` for NaN.
  - `filter_data(data, condition)`: returns a list of items for which `condition` is truthy.
  - `create_adder(n)`: returns a function `add(x)` returning `x + n`.
  - `extract_unique(data)`: returns unique items in first-occurrence order (supports unhashable items).
  - `recursive_replace(data, target, replacement)`: replaces matching scalars inside nested lists, tuples and dict values; returns the same kind.
  - `batch_map_replace(data, mapping)`: single-pass mapping replacement for lists, tuples, dict values or single values.
- `src/scoring.py`: runs all unit tests in `tests/`, groups results by module, computes pass rates and scores (each module = pass rate x 100; total = mean of module scores).
- `src/main.py`: command-line entry point.

## Testing Methods

Run the unit tests and the score report:

    python src/scoring.py --id E1001 --name "Alice"

Optionally save a JSON report:

    python src/scoring.py --id E1001 --name "Alice" --output reports/alice.json

## Command-Line Usage

Run the demo, tests and scoring in one command:

    python src/main.py --id E1001 --name "Alice"

Options:

- `--id`: employee ID for identity marking.
- `--name`: user name for identity marking.
- `--skip-demo`: skip the functional demo.
- `--skip-tests`: skip unit tests and scoring.
- `--output PATH`: save the JSON score report.

Exit code is `0` when the total score is 100, otherwise `1`, which makes it suitable for CI/CD.

## FAQ

- **Why does `extract_unique` treat `1` and `1.0` as duplicates?** Python hashing and equality treat them as equal.
- **Why are lists always traversed by `recursive_replace`?** Containers are processed structurally; only scalar values are compared with `target`.
- **Why does the score show less than 100?** Some tests failed or were skipped; check the per-module table for details.
- **Does `batch_map_replace` chain mappings?** No. Each element is mapped once, so `{"a": "b", "b": "c"}` maps `"a"` to `"b"`, not `"c"`.
