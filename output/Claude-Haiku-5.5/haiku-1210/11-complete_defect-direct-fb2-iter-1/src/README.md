# Data Processing & Automated Testing Platform

A local, standard-library-only platform for common data processing operations
and automated verification. Everything runs from the command line, so it fits
into CI/CD or data pipeline scripts.

## Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

## Project Layout

```
src/
  main.py      Command-line entry point (demo, tests, scoring, archiving)
  utils.py     Data processing module
  scoring.py   Local score calculation and report generation
  README.md    This document
tests/         Unit tests (one file per module, named test_<module>.py)
```

## Module Description

`utils.py` provides:

- `compare_numbers(a, b)` - returns -1, 0 or 1 for two real numbers.
- `filter_data(data, condition)` - keeps items for which `condition(item)` is truthy.
- `create_adder(n)` - returns a function `x -> x + n`.
- `extract_unique(data)` - removes duplicates while keeping first-occurrence order.
- `recursive_replace(data, target, replacement)` - replaces `target` in nested lists,
  tuples and dict values; returns the same kind of structure.
- `batch_map_replace(data, mapping)` - replaces elements according to a dict mapping
  in nested structures; returns the same kind of structure.

## Testing Methods

Run every function demo, all unit tests and the score report:

```
python src/main.py
```

Run only the unit tests:

```
python src/main.py --test
```

## Command-Line Usage

| Option               | Description                                          |
|----------------------|------------------------------------------------------|
| `--demo`             | Run the function demo                                |
| `--test`             | Run unit tests in `tests/`                           |
| `--score`            | Print the module pass-rate and total score report    |
| `--user-id ID`       | Employee ID or other identifier                      |
| `--user-name NAME`   | User name                                            |
| `--archive PATH`     | Save the score report as JSON to `PATH`              |

Example:

```
python src/main.py --score --user-id E001 --user-name Alice --archive reports/E001.json
```

The process exits with status 0 when all tests pass and 1 otherwise.

## Scoring

Each `tests/test_<module>.py` file is treated as one module. Its score is
`passed / total * 100`. The total score is the overall pass rate across all tests.

## FAQ

**Why does the tests run fail to find `utils`?**
Run commands from the project root, and make sure test files insert `src/` into
`sys.path` (or rely on `python src/main.py`, which does this automatically).

**Can I use Python versions older than 3.10?**
The code targets Python 3.10 and uses only the standard library.

**Where are the reports stored?**
Only when `--archive PATH` is given. Otherwise the report is printed to the console.
