# Data Processing and Automated Testing Platform

## Environment Setup

- Python 3.10 or later. No third-party packages are required (standard library only).

## Modules

- `utils.py` – data processing functions:
  - `compare_numbers(a, b)` returns -1 / 0 / 1.
  - `filter_data(data, condition)` keeps items for which `condition` is truthy.
  - `create_adder(n)` returns a function that adds `n`.
  - `extract_unique(data)` removes duplicates while keeping first-occurrence order.
  - `recursive_replace(data, target, replacement)` replaces values inside nested lists, tuples and dict values.
  - `batch_map_replace(data, mapping)` maps values using a `{old: new}` dictionary.
- `scoring.py` – runs the unit tests in `tests/`, computes per-module pass rates and a total score (0–100).
- `cli.py` – command-line entry point.

## Testing

Unit tests live in the `tests/` directory (one file per functional module). Run:

    python src/cli.py --run-tests

## Command-Line Usage

    python src/cli.py --employee-id 1001 --name "Alice"          # run tests and print score
    python src/cli.py --employee-id 1001 --json-report results/1001.json
    python src/cli.py --demo                                     # show function examples
    python src/cli.py --run-tests --no-score                     # verbose tests only

The process exits with code 0 when all tests pass and 1 otherwise, so it can be used in CI pipelines.

## FAQ

- **No tests found?** Make sure the `tests/` directory exists at the project root and contains `test*.py` files.
- **Importing `utils`?** The scripts add `src/` to `sys.path` automatically; import with `import utils`.
- **Why does `compare_numbers` raise an error?** Non-numeric inputs (including booleans and NaN) are rejected with `TypeError` or `ValueError`.
