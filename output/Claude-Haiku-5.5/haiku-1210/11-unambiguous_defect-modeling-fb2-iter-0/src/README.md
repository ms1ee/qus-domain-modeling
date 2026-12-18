# Data Processing and Automated Testing Platform

A localized, command-line driven platform for common data processing operations,
with automated unit tests and local score feedback. Standard library only.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

```bash
python --version   # must be 3.10+
```

Project layout:

```
project-root/
├── src/
│   ├── __init__.py   # package metadata
│   ├── utils.py      # data processing functions
│   ├── scoring.py    # per-module test execution and score report
│   ├── cli.py        # command-line entry point
│   └── README.md     # this document
├── tests/            # unit tests (test_<module>.py), managed here
└── reports/          # generated score reports (JSON)
```

## 2. Module Description

### Data Processing Module (`src/utils.py`)

| Function | Description | Returns |
|----------|-------------|---------|
| `compare_numbers(a, b)` | Numeric comparison for sorting / threshold checks | `-1`, `0`, `1` |
| `filter_data(data, condition)` | Keeps items for which `condition(item)` is truthy | `list` |
| `create_adder(n)` | Builds a function `x -> x + n` | callable |
| `extract_unique(data)` | Removes duplicates, keeps first-occurrence order | `list` |
| `recursive_replace(data, target, replacement)` | Replaces matching elements in nested lists, tuples and dict values | same kind as `data` |
| `batch_map_replace(data, mapping)` | Maps many old values to new values in one pass | same kind as `data` |

Notes:
- `compare_numbers` raises `TypeError` for non-numeric input (bool excluded) and `ValueError` for NaN.
- Dict keys are never replaced; only values are processed.
- Matching in `recursive_replace` is type-strict (`1` does not match `True`).
- Inputs are never mutated; new structures are returned.

### Scoring Module (`src/scoring.py`)

- Loads each module's test file from `tests/` and runs it with `unittest`.
- Computes per-module pass rate: `passed / run`.
- Module score = pass rate × module weight; total score = sum of module scores (max 100).
- Writes a JSON report to `reports/score_<employeeId>_<timestamp>.json`.

### Command-Line Interface (`src/cli.py`)

Handles one-click execution, parameterized submission and identity marking.

## 3. Testing Methods

Unit tests live in `tests/` and cover normal, abnormal and boundary scenarios.
Run all tests through the platform:

```bash
python -m src.cli test
```

Or with the standard library runner:

```bash
python -m unittest discover -s tests -v
```

## 4. Command-Line Usage

```bash
# Run everything: demo, unit tests and scoring (default)
python -m src.cli

# Identify the submitter
python -m src.cli --employee-id E1001 --name "Alice" all

# Run only the demo
python -m src.cli demo

# Run only the unit tests
python -m src.cli test

# Run tests and write the score report
python -m src.cli --employee-id E1001 --name "Alice" score
```

Exit codes:
- `0` – all tests passed.
- `1` – one or more tests failed or a test module could not be loaded.
- `2` – unexpected execution error.

For CI/CD integration, check the exit code; the report is written under `reports/`.

## 5. FAQs

**Q: Why does `score` report a module with 0 tests?**
The test file `tests/test_<module>.py` is missing or failed to import. Check the message in the Note column.

**Q: Can I import the utilities from my own script?**
Yes. Either `from src.utils import compare_numbers` (from the project root) or `from utils import compare_numbers` (with `src/` on `sys.path`).

**Q: Where are reports stored?**
In the `reports/` directory at the project root, as JSON files named by employee ID and timestamp.

**Q: Why does `compare_numbers` raise an error for `True`?**
Booleans are excluded on purpose so that logical values are not silently treated as numbers.

**Q: Does the platform need internet access or extra packages?**
No. It uses only the Python 3.10 standard library.
