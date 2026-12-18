# Data Processing & Automated Testing Platform

A localized, standard-library-only Python 3.10 platform for common data
processing operations, automated unit testing, and local score feedback.
All functionality is available from the command line.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

```bash
python --version   # should print Python 3.10.x or newer
```

## 2. Project Layout

```
project-root/
├── src/
│   ├── __init__.py   # package marker
│   ├── utils.py      # data processing module
│   ├── scoring.py    # local scoring and report generation
│   ├── main.py       # command-line entry point
│   └── README.md     # this document
├── tests/            # unit tests (test_<module>.py), managed here
└── reports/          # generated score reports (JSON), created on demand
```

## 3. Module Description

`src/utils.py` provides:

| Function | Description |
|----------|-------------|
| `compare_numbers(a, b)` | Returns -1, 0 or 1. Raises `TypeError` for non-numeric input and `ValueError` for NaN. |
| `filter_data(data, condition) -> list` | Keeps the items for which `condition(item)` is true. Input must be a list or tuple. |
| `create_adder(n) -> callable(x)` | Returns a function that adds `n` to its argument. |
| `extract_unique(data) -> list` | Returns elements occurring exactly once, in original order. |
| `recursive_replace(data, target, replacement)` | Replaces matching elements in nested lists, tuples and dict values. Returns the same kind as the input. |
| `batch_map_replace(data, mapping)` | Applies many `old -> new` replacements in one pass (no chaining). `mapping` is a dict or a list of `(old, new)` pairs. |

`src/scoring.py` runs each `tests/test_<module>.py`, computes the pass rate
per module, and computes the total score as the mean of module pass rates
(0–100). Skipped tests count as not passed.

## 4. Running Tests

Run everything from the project root:

```bash
python src/main.py --employee-id E001 --name "Alice" test
```

Or with the standard library directly:

```bash
python -m unittest discover -s tests -t tests
```

## 5. Command-Line Usage

```bash
python src/main.py [--employee-id ID] [--name NAME] [--report-dir DIR] [command]
```

| Command | Effect |
|---------|--------|
| `all` (default) | Runs the demo, the unit tests, and the scoring report. |
| `run` | Runs the demo only. |
| `test` | Runs the unit tests only. Exit code is 1 if any test fails. |
| `score` | Runs the tests per module, prints the score table, and saves a JSON report. |

Identity parameters `--employee-id` and `--name` are printed in the banner and
recorded in the saved report. The report is written to `reports/` by default,
with a filename such as `score_E001_20240101_120000.json`.

Example for CI:

```bash
python src/main.py --employee-id E001 --name "Alice" all || exit 1
```

## 6. FAQ

**Q: `ModuleNotFoundError` when running the tests?**
Run commands from the project root, and make sure `tests/` exists.

**Q: Why does `filter_data` keep items instead of dropping them?**
The condition decides what is kept: an item is retained when `condition(item)`
is true. To drop matching items, negate the condition, for example
`filter_data(data, lambda x: not is_bad(x))`.

**Q: Does `recursive_replace` change dict keys?**
No. Only dict values are processed.

**Q: Can `compare_numbers` compare strings?**
No. Only real numbers (int, float, Fraction, Decimal and similar) are accepted.
Booleans are rejected.

**Q: My report shows 0 modules.**
No `tests/test_*.py` files were found. Add test files to `tests/` for each module.

**Q: Where are reports stored?**
In `reports/` under the project root, or in the directory given by `--report-dir`.
