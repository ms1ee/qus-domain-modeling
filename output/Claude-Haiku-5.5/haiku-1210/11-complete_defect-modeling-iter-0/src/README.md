# Data Processing & Automated Testing Platform

A localized, standard-library-only Python platform for common data processing
operations, automated unit testing and local score feedback. Everything runs from
the command line, so it can be plugged into CI/CD or data pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

```bash
python --version   # must be 3.10+
```

Project layout:

```
project-root/
├── src/          # source code (this package)
│   ├── __init__.py
│   ├── __main__.py   # `python -m src` entry point
│   ├── cli.py        # command-line interface
│   ├── scoring.py    # test execution, pass rates, score report
│   ├── utils.py      # data processing functions
│   └── README.md
└── tests/        # unit tests (test_*.py), one file per module
```

## 2. Module Description

`src/utils.py` provides the data processing module:

| Function | Description |
|----------|-------------|
| `compare_numbers(a, b)` | Returns `-1`, `0` or `1`. Raises `TypeError` for non-numbers and `ValueError` for NaN. |
| `filter_data(data, condition) -> list` | Keeps items for which `condition(item)` is truthy. |
| `create_adder(n) -> callable(x)` | Returns a function that adds `n` to its argument. |
| `extract_unique(data) -> list` | Removes duplicates while keeping first-occurrence order. |
| `recursive_replace(data, target, replacement)` | Replaces `target` in nested lists, tuples and dict values. Returns the same kind of structure. |
| `batch_map_replace(data, mapping)` | Replaces many elements at once using a dict `{old: new}` (or `(old, new)` pairs). Returns the same kind of structure. |

`src/scoring.py` runs the unit tests in `tests/`, classifies each test as
`normal`, `abnormal` or `boundary` (from its name), computes per-module pass
rates and scores, and builds the total score (the average of module scores, 0–100).

`src/cli.py` ties everything together.

## 3. Testing Methods

Unit tests live in `tests/`, one file per module, named `test_<module>.py`
(for example `tests/test_utils.py`). Each test name should indicate its scenario:

- `test_<function>_normal_...` for normal scenarios,
- `test_<function>_invalid_...` / `..._error_...` for abnormal scenarios,
- `test_<function>_boundary_...` / `..._empty_...` for boundary scenarios.

Run the tests with the standard library:

```bash
python -m unittest discover -s tests -t tests
```

Or use the platform, which runs the tests and prints the score report:

```bash
python -m src --employee-id E001 --name "Alice"
```

## 4. Command-Line Usage

```bash
python -m src [options]
```

| Option | Description |
|--------|-------------|
| `-e, --employee-id ID` | Employee ID for result archiving (default `UNKNOWN`). |
| `-n, --name NAME` | User name for result archiving (default `UNKNOWN`). |
| `--tests-dir DIR` | Directory with `test_*.py` files (default `<project>/tests`). |
| `-o, --output FILE` | Write the score report as JSON to `FILE`. |
| `--json` | Print the score report as JSON to stdout. |
| `--demo` | Print examples of every processing operation. |

Examples:

```bash
# Run all tests and print the text score report
python -m src -e E1024 -n "Bob Li"

# Show the demo, then save a JSON report for archiving
python -m src -e E1024 -n "Bob Li" --demo -o reports/E1024.json

# Machine-readable output for CI (exit code 0 only if all tests pass)
python -m src --json
```

The exit code is `0` when all unit tests pass and `1` otherwise, so the command
can gate a CI job.

## 5. FAQ

**Q: The report says "No unit tests found."**
A: Check that `tests/` exists and that the files are named `test_*.py`. You can
point to another directory with `--tests-dir`.

**Q: Why does `python -m src` fail with "No module named src"?**
A: Run the command from the project root (the directory that contains `src/`).

**Q: How is the total score calculated?**
A: Each module's score is `passed / total * 100`. The total score is the simple
average of all module scores, rounded to two decimals.

**Q: Does `compare_numbers` accept strings?**
A: No. Only `int` and `float` (excluding `bool`) are accepted; other types raise `TypeError`.

**Q: Can `recursive_replace` change dictionary keys?**
A: No. Only dictionary values are processed; keys are kept as they are.

**Q: Can I use `batch_map_replace` with a list of pairs?**
A: Yes. `mapping` can be a dict or an iterable of `(old, new)` pairs. Replacements
are applied in a single pass, so a replaced value is never replaced again.

**Q: Are the tests affected by printed output?**
A: The runner silences stdout and stderr while the tests execute, so the report stays readable.
