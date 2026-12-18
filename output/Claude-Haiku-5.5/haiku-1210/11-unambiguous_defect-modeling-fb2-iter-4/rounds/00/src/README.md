# Local Data Processing & Automated Testing Platform

A standard-library-only Python 3.10 platform for common data processing
operations, with automated unit tests and a local scoring script.

## Environment Setup

- Python 3.10 or newer (no third-party packages required).
- Run all commands from the project root directory.

## Module Description

`src/utils.py` provides:

- `compare_numbers(a, b)` - returns -1, 0 or 1.
- `filter_data(data, condition)` - keeps items for which `condition` is true.
- `create_adder(n)` - returns a function that adds `n` to its argument.
- `extract_unique(data)` - unique elements in first-occurrence order.
- `recursive_replace(data, target, replacement)` - replaces values in nested lists, tuples and dict values.
- `batch_map_replace(data, mapping)` - replaces each element found in `mapping` in nested data.

## Testing Methods

Unit tests live in `tests/` and are discovered automatically:

    python src/main.py test
    python src/main.py test --verbose

## Command-Line Usage

    python src/main.py info
    python src/main.py score --format text
    python src/main.py score --format json --output report.json
    python src/main.py run --employee-id E1001 --name "Alice"
    python src/main.py demo

- `score` runs all tests and prints per-module pass rates, module scores and the total score.
- `run` does the same and exits with code 0 only if every test passes.
- When `--employee-id` (and optionally `--name`) is given, the score report is archived as JSON in `submissions/` (or the directory given by `--archive-dir`).

Scoring rules: module score = module pass rate x 100; total score = mean of module scores.

## FAQ

- **Why does `--name` fail?** `--name` requires `--employee-id`.
- **Exit code 2?** Usually an invalid argument or a missing tests directory.
- **Exit code 1 from `run`?** At least one test failed or was skipped.
- **Where are archives stored?** In `submissions/` under the project root by default.
