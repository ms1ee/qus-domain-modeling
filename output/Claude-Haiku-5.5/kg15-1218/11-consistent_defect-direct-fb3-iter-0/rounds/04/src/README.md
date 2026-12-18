# Data Processing & Automated Testing Platform

A localized, standard-library-only Python 3.10 platform for common data
processing operations, with automated unit tests and local scoring. It is
fully driven from the command line, so it can be integrated into CI/CD or data
pipeline scripts.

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
│   ├── main.py          # command-line entry point
│   ├── scoring.py       # local test runner and score calculator
│   ├── README.md        # this document
│   └── utils/
│       ├── __init__.py  # public API
│       ├── comparator.py
│       ├── filters.py
│       ├── adder.py
│       ├── unique.py
│       └── replacer.py
└── tests/               # unit tests (test_*.py), managed centrally
```

## 3. Module Description

All functions are importable from the `utils` package (with `src/` on
`sys.path`):

| Function | Description |
|----------|-------------|
| `compare_numbers(a, b)` | Returns `-1`, `0` or `1`. Raises `TypeError` for non-numbers (bool rejected) and `ValueError` for NaN. |
| `filter_data(data, condition) -> list` | Returns a new list of items for which `condition(item)` is truthy. To drop matching items (e.g. log cleaning), negate the condition. |
| `create_adder(n) -> callable(x)` | Returns a function computing `x + n`. |
| `extract_unique(data) -> list` | Returns elements occurring exactly once, preserving original order. Works with unhashable elements too. |
| `recursive_replace(data, target, replacement)` | Replaces every element equal to `target` in nested lists, tuples and dicts (dict values only; keys are untouched). Returns the same kind as the input. |
| `batch_map_replace(data, mapping)` | Applies an `old -> new` mapping to all elements in one simultaneous pass, including nested structures. Returns the same kind as the input. |

Example:

```python
import sys
sys.path.insert(0, "src")
from utils import compare_numbers, batch_map_replace

compare_numbers(3, 7)                             # -1
batch_map_replace(["red", ["green"]], {"red": "R", "green": "G"})  # ['R', ['G']]
```

## 4. Testing Methods

Each functional module has its own unit tests in `tests/`, covering normal,
abnormal and boundary cases. Run them with:

```
python src/main.py --command test
```

## 5. Command-Line Usage

```
python src/main.py                                   # demo + scoring (default "all")
python src/main.py --command demo                    # show function examples only
python src/main.py --command test                    # verbose unit test run
python src/main.py --command score                   # run tests and print scores
python src/main.py --user-id E1001 --name "Alice" --report score_report.json
```

Options:

- `--command {all,demo,test,score}`: what to run (default `all`).
- `--user-id`: employee ID or other identifier, stored in the report.
- `--name`: user name, stored in the report.
- `--report`: optional path for a JSON score report.

The exit code is `0` when every test passes (full score) and `1` otherwise,
so the command can gate CI pipelines.

## 6. Scoring

Each test module (one file per `tests/test_*.py`) receives an equal share of
100 points. A module's score equals its pass rate multiplied by its share.
The total score is the sum of all module scores. The report includes the
user identity, a timestamp, per-module counts and the total score.

## 7. FAQ

**Q: Why does `filter_data` keep matching items?**
It retains items for which the condition is true. For cleaning tasks where
matching items should be dropped, pass a negated condition.

**Q: Does `recursive_replace` modify my input?**
No. It builds and returns new structures.

**Q: Are dict keys replaced?**
No. Only dict values are processed.

**Q: A module shows 0 points with an error message. Why?**
The test file failed to import. Check the `error` line printed under the
module row.

**Q: Can I run the code from another directory?**
Yes. `main.py` resolves its own paths. Reports are written relative to the
current working directory unless you pass an absolute `--report` path.
