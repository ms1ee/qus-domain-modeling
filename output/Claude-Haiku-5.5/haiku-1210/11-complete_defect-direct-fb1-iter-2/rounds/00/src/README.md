# Data Processing & Automated Testing Platform

A local, standard-library-only Python 3.10 platform for common data processing
operations, automated unit testing, and local score feedback. It is driven entirely
from the command line, so it can be integrated into CI/CD or data pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer (no third-party packages required).
- Clone or copy the project, then run all commands from the project root
  (the directory that contains `src/` and `tests/`).

```bash
python --version   # should print Python 3.10.x or newer
```

## 2. Project Layout

```
project_root/
├── src/
│   ├── __init__.py
│   ├── __main__.py        # entry point for `python -m src`
│   ├── cli.py             # command-line interface
│   ├── scoring.py         # per-module test statistics and scoring
│   ├── README.md          # this document
│   └── utils/             # data processing module
│       ├── __init__.py
│       ├── numeric.py     # compare_numbers
│       ├── filtering.py   # filter_data
│       ├── adders.py      # create_adder
│       ├── unique.py      # extract_unique
│       └── replacer.py    # recursive_replace, batch_map_replace
├── tests/                 # unit tests (test_<module>.py files)
└── reports/               # archived score reports (created automatically)
```

## 3. Module Description

All functions are importable from the top-level `utils` package once `src/` is on
`sys.path` (the CLI does this automatically).

| Function | Signature | Returns | Purpose |
|---|---|---|---|
| `compare_numbers` | `(a, b)` | `-1`, `0`, or `1` | Numeric comparison for sorting and thresholds. Raises `TypeError` for non-numbers (bool is rejected). |
| `filter_data` | `(data, condition)` | `list` | Keeps elements for which `condition(x)` is truthy. |
| `create_adder` | `(n)` | callable `f(x)` | Returns a function computing `x + n`. |
| `extract_unique` | `(data)` | `list` | Removes duplicates while keeping first-occurrence order. Works with unhashable items. |
| `recursive_replace` | `(data, target, replacement)` | same kind as `data` | Replaces `target` in nested lists, tuples, dict values, and single values. |
| `batch_map_replace` | `(data, mapping)` | same kind as `data` | Applies a `{old: new}` mapping to every element of nested data. |

Example:

```python
from utils import compare_numbers, filter_data, create_adder, extract_unique
from utils import recursive_replace, batch_map_replace

compare_numbers(3, 5)                      # -1
filter_data([1, 2, 3, 4], lambda x: x > 2) # [3, 4]
create_adder(10)(5)                        # 15
extract_unique([3, 1, 3, 2, 1])            # [3, 1, 2]
recursive_replace({"a": ["x"]}, "x", "y")  # {"a": ["y"]}
batch_map_replace(["cat", "dog"], {"cat": "kitten"})  # ["kitten", "dog"]
```

## 4. Command-Line Usage

Run from the project root:

```bash
python -m src                                   # same as "all"
python -m src demo                              # demonstrate all utilities
python -m src test                              # run all unit tests
python -m src score --user-id E001 --name "Alice"  # run tests, score, archive report
python -m src all --user-id E001 --name "Alice"    # demo + test + score
```

Options:

- `--user-id` (alias `--id`): employee ID or other identity marker. Default `anonymous`.
- `--name`: name of the submitter (optional).

Exit codes: `0` on success (all tests passed for `test`/`all`), `1` if any test failed,
`2` for an unknown command.

## 5. Testing Methods

- Tests live in `tests/`, one file per module, named `test_<module>.py`
  (for example `test_numeric.py`, `test_replacer.py`).
- Each module's tests should cover normal, abnormal, and boundary cases.
- `python -m src test` runs every test file with verbose output.
- `python -m src score` runs each `test_<module>.py` separately and computes:
  - per-module total, passed, failed, errors, skipped, pass rate, and score (0–100);
  - a total score equal to the average of module scores.
- Each scoring run is archived as JSON in `reports/<user-id>_<timestamp>.json`.

## 6. Scoring Rules

- Module pass rate = passed tests / total tests (skipped tests count as not passed).
- Module score = pass rate × 100.
- Total score = mean of module scores (0 if no test modules are found).

## 7. FAQ

**Q: Why does `python -m src` fail with "No module named src"?**
Run the command from the project root, the directory that contains `src/`.

**Q: Why is `utils` not found when I import it in my own script?**
Add the `src` directory to `sys.path` first:
```python
import sys
sys.path.insert(0, "src")
from utils import compare_numbers
```

**Q: Does `compare_numbers` accept strings?**
No. It accepts `int` and `float` only and raises `TypeError` otherwise. Booleans are rejected.

**Q: Does `extract_unique` work with lists or dicts as elements?**
Yes. Unhashable elements are compared by equality.

**Q: How are `recursive_replace` and `batch_map_replace` different?**
`recursive_replace` replaces a single target value. `batch_map_replace` applies a whole
dictionary of replacements at once. Both traverse nested lists, tuples, and dicts
(dict keys are never modified).

**Q: Where do the score reports go?**
Into `reports/` at the project root, as JSON files named after the user ID and timestamp.

**Q: The score is 0 even though tests exist.**
Make sure test files are named `test_*.py` and located directly in `tests/`.
