# Data Processing & Automated Testing Platform

A localized, standard-library-only Python 3.10 platform for common data
processing operations and automated verification. Everything is driven from
the command line, so it can be plugged into CI/CD or pipeline scripts.

## Environment Setup

- Python 3.10 or newer (no third-party packages required).
- Run all commands from the project root directory.

## Module Description

`src/utils.py` provides:

| Function | Purpose |
|----------|---------|
| `compare_numbers(a, b)` | Returns -1, 0 or 1 for numeric comparison. |
| `filter_data(data, condition)` | Keeps items for which `condition` is truthy. |
| `create_adder(n)` | Returns a function `x -> x + n`. |
| `extract_unique(data)` | Removes duplicates, preserving first-occurrence order. |
| `recursive_replace(data, target, replacement)` | Replaces `target` in nested lists/tuples/dict values. |
| `batch_map_replace(data, mapping)` | Replaces elements using a dict of `old -> new` mappings. |

`src/scoring.py` runs the unit test files in `tests/`, computes per-module
pass rates and scores, and builds a report.

`src/cli.py` is the command-line entry point.

## Testing Methods

Unit tests live in `tests/` and follow the naming pattern `test_<module>.py`.
Each module is scored by its pass rate (score = pass rate x 100); the total
score is the average of module scores.

## Command-Line Usage

```
python -m src.cli demo                      # run example calls of all functions
python -m src.cli test                      # run all unit tests (verbose)
python -m src.cli score --employee-id E001 --name "Alice"
python -m src.cli score --employee-id E001 --name "Alice" --output report.json
python -m src.cli run --employee-id E001 --name "Alice" --output report.json
python -m src.cli score --json              # print the report as JSON
```

The `score` and `run` commands exit with code 0 only when all tests pass,
which makes them suitable for CI pipelines.

`--employee-id` and `--name` must be provided together; they are stored in the
generated report to identify the submission.

## FAQ

**Q: Why does `python src/cli.py` fail?**
Run the package as a module from the project root: `python -m src.cli`.

**Q: `compare_numbers` raises `TypeError`.**
Only `int` and `float` are accepted; `bool` and strings are rejected. NaN raises `ValueError`.

**Q: Does `recursive_replace` modify my input?**
No. It returns a new structure of the same kind.

**Q: Where is the JSON report written?**
To the path given by `--output`. Without it, only the text summary is printed.
