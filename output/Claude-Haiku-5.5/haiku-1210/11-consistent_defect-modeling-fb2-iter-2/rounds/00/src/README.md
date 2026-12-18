# Data Processing & Automated Testing Platform

A localized, standard-library-only Python 3.10 platform for common data
processing operations, automated unit testing, and local score feedback.
It has no graphical interface; everything runs from the command line, so it
can be integrated into CI/CD or data pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

Run all commands from the project root directory (the directory that contains `src/` and `tests/`).

## 2. Module Description

All data processing functions live in `src/utils.py`:

| Function | Purpose |
| --- | --- |
| `compare_numbers(a, b)` | Returns `-1`, `0` or `1` for numeric comparison. |
| `filter_data(data, condition)` | Returns a list of items for which `condition(item)` is true. |
| `create_adder(n)` | Returns a function `x -> x + n`. |
| `extract_unique(data)` | Returns elements that occur exactly once, in original order. |
| `recursive_replace(data, target, replacement)` | Replaces `target` recursively in lists, dicts (values) and tuples; returns the same kind. |
| `batch_map_replace(data, mapping)` | Applies a `{old: new}` mapping to elements, recursively; returns the same kind. |

Other modules:

- `src/scoring.py` – discovers and runs tests in `tests/`, computes per-module pass rates and scores, and formats reports.
- `src/cli.py` – command-line entry point.
- `src/__main__.py` – enables `python -m src`.

## 3. Testing Methods

Unit tests are stored in the `tests/` directory, one file per functional module,
named `test_<module>.py` (for example `test_utils.py`). Each file should cover
normal, abnormal and boundary scenarios.

The scorer groups test results by the module name taken from the file name
(`test_<module>.py` -> `<module>`), so each test file forms one scored module.

## 4. Command-Line Usage

```bash
# Run all tests and print the score report
python -m src

# Identify the submission
python -m src --employee-id E1001 --name "Alice"

# Produce a JSON report and archive it
python -m src --employee-id E1001 --name "Alice" --format json --output reports/alice.json

# Use a custom tests directory
python -m src --tests-dir path/to/tests

# Show a demonstration of the data processing functions
python -m src --demo
```

Exit codes: `0` when at least one test ran and all tests passed; `1` otherwise.
This makes the command directly usable in CI/CD pipelines.

## 5. Score Calculation

- Module pass rate = passed tests / total tests in the module.
- Module score = pass rate × 100.
- Total score = average of all module scores (0–100).

## 6. FAQ

**Q: Why does the report say "No tests found"?**
The `tests/` directory is missing or contains no `test_*.py` files.

**Q: `filter_data` keeps or drops items?**
`filter_data` keeps the items for which the condition returns true. To drop
matching items (for cleaning or log filtering), pass a negated condition, e.g.
`filter_data(logs, lambda line: "DEBUG" not in line)`.

**Q: What types does `compare_numbers` accept?**
Real numbers (`int`, `float`, `Fraction`, `Decimal`-free real types). Booleans and
non-numeric values raise `TypeError`.

**Q: Why is my identity not shown in the report?**
Pass `--employee-id` and/or `--name`. The identity tag is derived from them and
is included in the report.

**Q: Does the platform need internet access or extra packages?**
No. It uses only the Python standard library.
