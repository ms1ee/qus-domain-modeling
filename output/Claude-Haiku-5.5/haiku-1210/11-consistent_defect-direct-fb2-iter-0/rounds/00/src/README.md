# Data Processing and Automated Testing Platform

A local, standard-library-only platform for common data processing operations
and automated verification of their correctness. Everything runs from the
command line, so it can be used in CI/CD or data pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

Project layout:

```
project-root/
├── src/
│   ├── main.py          # command-line entry point
│   ├── scoring.py       # per-module test runner and score reporter
│   ├── README.md
│   └── utils/           # data processing modules
└── tests/               # unit tests (test_<module>.py)
```

## 2. Module Description

All functions are imported from the `utils` package (the `src/` directory must
be on `sys.path`; `main.py` and `scoring.py` handle this automatically).

| Function | Module | Description |
|----------|--------|-------------|
| `compare_numbers(a, b)` | `utils/comparison.py` | Returns -1, 0 or 1. Raises `TypeError` for non-numbers and `ValueError` for NaN. |
| `filter_data(data, condition)` | `utils/filtering.py` | Returns a new list with the items for which `condition` is true. To drop matching items, negate the condition. |
| `create_adder(n)` | `utils/adder.py` | Returns a function `f(x) = x + n`. |
| `extract_unique(data)` | `utils/unique.py` | Returns elements occurring exactly once, in original order. Supports unhashable items. |
| `recursive_replace(data, target, replacement)` | `utils/recursive.py` | Replaces matching leaf values inside lists, tuples and dict values. Returns the same kind as the input. |
| `batch_map_replace(data, mapping)` | `utils/mapping.py` | Replaces leaf values using a `{old: new}` dict in a single pass (no chaining). Returns the same kind as the input. |

Structure rules for the last two functions: `data` may be a list, a dict (only
values are processed, keys are kept), or a single value. Tuples are rebuilt as
tuples.

## 3. Testing Methods

Unit tests live in `tests/` and are named `test_<module>.py`, where `<module>`
is one of: `comparison`, `filtering`, `adder`, `unique`, `recursive`, `mapping`.
Each test file should cover normal, abnormal and boundary cases.

Run all tests through the scorer (recommended):

```
python src/scoring.py --user-id E001 --user-name "Alice"
```

Or with the standard library directly:

```
python -m unittest discover -s tests -v
```

## 4. Command-Line Usage

One command runs the function demo, all module tests and the scoring:

```
python src/main.py --user-id E001 --user-name "Alice"
```

Options:

| Option | Meaning |
|--------|---------|
| `--user-id ID` | Employee ID or other identifier, included in the report |
| `--user-name NAME` | Submitter name, included in the report |
| `--skip-demo` | Do not print the function demonstration |
| `--skip-tests` | Do not run tests or scoring |
| `--output PATH` | Write the JSON score report to PATH |

Exit code is `0` when the total score is 100 (or when `--skip-tests` is used),
and `1` otherwise, so the command can gate CI pipelines.

### Score Report

Each module's score is its test pass rate times 100. The total score is the
equal-weighted average of the module scores. The JSON report contains the user
identity, a timestamp, per-module counts, and the total score.

## 5. FAQ

**Q: Why does `filter_data` keep items instead of dropping them?**
A: `filter_data` retains items where the condition is true. For cleaning or
log filtering where matching items should be dropped, pass a negated
condition, such as `lambda x: not is_noise(x)`.

**Q: A module shows "(no tests found)". Why?**
A: The scorer looks for `tests/test_<module>.py`. Check the file name.

**Q: `compare_numbers` raises an error for `True` or `False`.**
A: Booleans are rejected on purpose to avoid silent mistakes in numeric logic.

**Q: Can I import the utilities from my own script?**
A: Yes. Add `src/` to `sys.path` and then run `from utils import compare_numbers`.

**Q: Does `recursive_replace` replace whole sublists?**
A: No. Replacement applies to leaf values. Containers are always traversed, so
the result keeps the same container structure.
