# Data Processing and Automated Testing Platform

A localized, command-line driven platform for common data processing
operations and automated verification of their correctness. It uses only the
Python 3.10 standard library and has no graphical interface, so it can be
integrated into CI/CD or data pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer (standard library only; no packages to install).
- Run all commands from the project root directory (the folder that contains
  `src/` and `tests/`).

Check your Python version:

```
python --version
```

## 2. Module Description

All data processing functions live in `src/utils.py`:

| Function | Purpose |
|----------|---------|
| `compare_numbers(a, b)` | Returns -1, 0 or 1 for numeric comparison. |
| `filter_data(data, condition)` | Returns a list of items for which `condition` is true. |
| `create_adder(n)` | Returns a function `x -> x + n`. |
| `extract_unique(data)` | Returns unique elements in first-occurrence order. |
| `recursive_replace(data, target, replacement)` | Replaces matching elements in nested lists, tuples and dict values. |
| `batch_map_replace(data, mapping)` | Replaces elements using a mapping dictionary, recursively. |

Other files:

- `src/main.py` - command-line entry point.
- `src/scoring.py` - local scoring script (runs tests, computes pass rates and scores, archives reports).
- `src/__main__.py` - allows `python -m src`.

## 3. Testing Methods

Unit tests are stored in the `tests/` directory (files named `test_*.py`) and
cover normal, abnormal and boundary scenarios for each module.

Run the tests only:

```
python src/main.py test
```

Or with the standard library directly:

```
python -m unittest discover -s tests -t tests
```

## 4. Command-Line Usage

One-click run (demo, tests and scoring):

```
python src/main.py
```

Sub-commands:

| Command | Effect |
|---------|--------|
| `all` (default) | Demo, unit tests, and score report |
| `demo` | Prints examples of all data processing functions |
| `test` | Runs unit tests with verbose output |
| `score` | Runs tests silently and prints the score report |

Options:

| Option | Meaning |
|--------|---------|
| `-e, --employee-id ID` | Employee ID of the submitter (used in the report and file name) |
| `-n, --name NAME` | Name of the submitter |
| `--format {text,json}` | Output format of the score report |
| `--reports-dir DIR` | Directory for archived reports (default: `reports/`) |
| `--no-save` | Do not archive the report |

Examples:

```
python src/main.py score -e E1001 -n "Ann Lee"
python src/main.py score --format json --no-save
python -m src score -e E1001
```

Exit code is `0` when all tests pass and `1` otherwise, which makes the
command usable as a CI gate.

## 5. Score Report

Each test module produces:

- `passRate` = passed tests / total tests
- `score` = passRate x 100

The total score is the average of module scores. Reports are saved as JSON in
`reports/<employeeId>_<timestamp>.json` unless `--no-save` is given.

## 6. FAQ

**Q: Why does `compare_numbers` raise an error for `True` or strings?**
Booleans and non-numeric values are rejected with `TypeError` to avoid silent
mistakes. Only real numbers (int, float, Fraction, ...) are accepted.

**Q: Does `extract_unique` work with lists inside the data?**
Yes. Unhashable elements (such as lists or dicts) are compared by equality.

**Q: Are the input structures modified by `recursive_replace` or `batch_map_replace`?**
No. New structures are returned of the same kind as the input.

**Q: The score report says "No tests were found".**
Make sure the `tests/` directory exists at the project root and contains
files named `test_*.py`.

**Q: The import of `utils` fails when I run my own script.**
Add the `src/` directory to `sys.path`, or import with `from src import utils`
from the project root.
