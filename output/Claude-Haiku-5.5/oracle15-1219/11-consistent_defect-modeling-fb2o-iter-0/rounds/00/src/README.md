# Data Processing & Automated Testing Platform

A localized, standard-library-only platform for common data processing
operations, with automated tests and a local scoring tool. It is driven
entirely from the command line, so it can be integrated into CI/CD or data
pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

Run all commands from the project root (the directory that contains `src/`
and `tests/`):

```bash
cd project-root
python --version
```

## 2. Project Layout

```
project-root/
├── src/
│   ├── __init__.py     # Platform name and version
│   ├── __main__.py     # Entry point for `python -m src`
│   ├── cli.py          # Command-line interface
│   ├── scoring.py      # Local scoring and report generation
│   ├── utils.py        # Data processing module
│   └── README.md       # This document
├── tests/              # Unit tests (test_<module>.py)
└── reports/            # Generated score reports and command log
```

## 3. Module Description

All functions live in `src/utils.py`.

| Function | Description |
|----------|-------------|
| `compare_numbers(a, b)` | Returns `-1`, `0` or `1` for `a < b`, `a == b`, `a > b`. Raises `TypeError` for non-numbers and `ValueError` for NaN. |
| `filter_data(data, condition)` | Returns a new list with the items for which `condition(item)` is true. |
| `create_adder(n)` | Returns a function `f(x)` that returns `x + n`. |
| `extract_unique(data)` | Returns the elements that occur exactly once, in original order. Works with unhashable items too. |
| `recursive_replace(data, target, replacement)` | Replaces `target` with `replacement` at every nesting level of lists, tuples and dicts (dict values only; keys are kept). Returns the same kind as the input. |
| `batch_map_replace(data, mapping)` | Replaces each element found in the `mapping` dict (old value to new value), recursively through nested containers. Returns the same kind as the input. |

Example:

```python
from src.utils import compare_numbers, extract_unique, recursive_replace

compare_numbers(2, 9)                          # -1
extract_unique([1, 2, 2, 3, 1, 4])             # [3, 4]
recursive_replace({"a": [1, "x"]}, "x", "y")   # {'a': [1, 'y']}
```

## 4. Testing Methods

Unit tests live in `tests/`, one file per functional module (for example
`tests/test_utils.py`). Each module's tests should cover normal, abnormal and
boundary scenarios.

Run all tests with verbose output:

```bash
python -m src test
```

## 5. Command-Line Usage

```bash
python -m src --help
python -m src --version
python -m src demo  --employee-id E1001 --name "Alice"
python -m src test  --employee-id E1001 --name "Alice"
python -m src score --employee-id E1001 --name "Alice"
python -m src score --employee-id E1001 --name "Alice" --output reports/my_score.json
python -m src run   --employee-id E1001 --name "Alice"
```

| Command | Purpose |
|---------|---------|
| `demo` | Prints examples of every data processing function. |
| `test` | Runs all unit tests in `tests/`. Exit code `0` means success. |
| `score` | Runs the tests per module, prints pass rates and scores, and saves a JSON report. |
| `run` | Runs `demo` followed by `score` in one step. |

Identity options `--employee-id` and `--name` are optional (default
`anonymous`). They are stored in the score report and the command log.

### Score Report

- Each module's **pass rate** = passed tests / total tests.
- Each module's **score** = pass rate × 100 (two decimal places).
- The **total score** is the average of all module scores.

Reports are saved by default to `reports/score_<employeeId>_<timestamp>.json`.
Every command is also appended to `reports/command_log.jsonl` with the
command name, its parameters and the execution time.

## 6. Integration

Because every command returns a meaningful exit code, the platform can be
used directly in scripts or CI pipelines:

```bash
python -m src test || exit 1
python -m src score --employee-id "$CI_USER_ID" --name "$CI_USER_NAME"
```

## 7. FAQ

**Q: `ModuleNotFoundError: No module named 'src'`**
Run the commands from the project root, not from inside `src/`.

**Q: The score is 0 and no tests are reported.**
Make sure the `tests/` directory exists in the project root and contains
files named `test_<module>.py` (for example `test_utils.py`).

**Q: What does `filter_data` keep?**
It keeps the items for which the condition returns a truthy value. To drop
matching items, negate the condition, e.g. `lambda x: not is_bad(x)`.

**Q: Does `recursive_replace` change dict keys?**
No. Only dict values are processed.

**Q: Where are the reports stored?**
In `reports/` under the project root, unless `--output` is given.

**Q: Python version?**
Python 3.10 or newer, standard library only.
