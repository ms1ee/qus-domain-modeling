# Data Processing & Automated Testing Platform

A localized, standard-library-only Python 3.10 platform for common data
processing operations and automated, scored testing. It has no graphical
interface; everything runs from the command line, so it can be plugged into
CI/CD or data pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

Check your version:

```
python --version
```

## 2. Project Layout

```
project-root/
├── src/
│   ├── utils.py      # Data processing module
│   ├── scoring.py    # Per-module pass rate and total score
│   ├── cli.py        # Command-line entry point
│   ├── __main__.py   # Enables `python -m src`
│   └── README.md     # This document
└── tests/            # Unit tests (test_<module>.py), one file per module
```

## 3. Module Description

`src/utils.py` provides the following functions:

| Function | Description |
|----------|-------------|
| `compare_numbers(a, b)` | Returns -1, 0 or 1 for real numbers `a < b`, `a == b`, `a > b`. Raises `TypeError` for non-numbers and `ValueError` for NaN. |
| `filter_data(data, condition) -> list` | Returns a new list with the items for which `condition(item)` is truthy. |
| `create_adder(n) -> callable(x)` | Returns a function that computes `x + n`. |
| `extract_unique(data) -> list` | Returns unique elements in order of first occurrence. Works with unhashable items too. |
| `recursive_replace(data, target, replacement)` | Replaces every `target` inside nested lists, tuples and dict values. Returns the same kind of structure. |
| `batch_map_replace(data, mapping)` | Replaces each element found in `mapping` (a dict of old -> new) across nested lists, tuples and dict values. Returns the same kind of structure. |

Matching in `recursive_replace` and `batch_map_replace` requires equal
values of the same type, so `True` does not match `1`. Dict keys are never
changed; only values are processed. Inputs are never modified in place.

`src/scoring.py` runs every `tests/test_*.py` file, computes the pass rate of
each module (score = pass rate × 100) and the total score (average of module
scores).

`src/cli.py` is the command-line interface.

## 4. Testing Methods

Unit tests live in the `tests/` directory at the project root, one file per
module, named `test_<module>.py` (for example `tests/test_utils.py`). Each
module's tests should cover normal, abnormal and boundary scenarios.

Run all tests and scoring with a single command (see section 5).

## 5. Command-Line Usage

Run from the project root:

```
python src/cli.py                       # run demo, tests and scoring (default: all)
python src/cli.py demo                  # run example calls of all functions
python src/cli.py test                  # run unit tests only
python src/cli.py score                 # run tests per module and print scores
```

Identity marking and result archiving:

```
python src/cli.py --user-id E1001 --name "Alice" score
python src/cli.py --user-id E1001 --name "Alice" --output reports/E1001.json all
```

Options:

| Option | Description |
|--------|-------------|
| `--user-id`, `--id` | Submitter identity, such as an employee ID. |
| `--name` | Submitter name. |
| `--output FILE` | Save the score report as JSON (used with `score` or `all`). |

Equivalent module form from the project root:

```
python -m src --user-id E1001 --name "Alice" all
```

Exit code: `0` when tests pass (or only scoring was requested), `1` when
any unit test fails or the tests directory is missing. Use the exit code in
CI scripts.

## 6. Score Report

The report shows for each module the number of passed and failed tests,
its score, the failed test names, and the total score out of 100. With
`--output`, the same information is saved as JSON together with the user
identity and timestamp.

## 7. FAQ

**Q: Why does `score` show a module with 0.00?**
The test file could not be loaded (for example, a syntax or import error),
or it contains no test cases. The error message is shown under the module.

**Q: Why is `python src/cli.py test` reporting "Tests directory not found"?**
Create a `tests/` directory at the project root, next to `src/`.

**Q: Do I need to install anything?**
No. The platform uses only the Python 3.10+ standard library.

**Q: How do I import the utilities in my own script?**
Add `src/` to `sys.path` and import the module directly:

```python
import sys
sys.path.insert(0, "src")
from utils import recursive_replace, batch_map_replace
```

**Q: Does `recursive_replace` change my input?**
No. It returns a new structure; the original data is left unchanged.

**Q: Can I use `1` and `True` interchangeably as targets?**
No. Matching requires the same type and an equal value.
