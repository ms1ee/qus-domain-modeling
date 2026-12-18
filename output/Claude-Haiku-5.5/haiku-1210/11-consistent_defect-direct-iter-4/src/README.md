# Data Processing and Automated Testing Platform

A local, standard-library-only platform for common data processing operations
and automated verification of their correctness. It is fully driven by the
command line, so it can be used directly in CI/CD or data pipeline scripts.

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
│   ├── scoring.py       # local scoring and report formatting
│   ├── README.md        # this document
│   └── utils/           # data processing module
│       ├── __init__.py
│       ├── comparison.py
│       ├── filtering.py
│       ├── adder.py
│       ├── unique.py
│       └── replacer.py
├── tests/               # all unit tests (test_<module>.py)
└── reports/             # archived JSON score reports (created automatically)
```

## 3. Module Description

All functions are available via `from utils import ...`.

| Function | Signature | Description |
|----------|-----------|-------------|
| `compare_numbers` | `compare_numbers(a, b) -> int` | Returns -1, 0 or 1. Raises `TypeError` for non-numbers (bool is rejected) and `ValueError` for NaN. |
| `filter_data` | `filter_data(data, condition) -> list` | Keeps the items for which `condition(item)` is truthy, in original order. |
| `create_adder` | `create_adder(n) -> callable(x)` | Returns a function `x -> x + n`. |
| `extract_unique` | `extract_unique(data) -> list` | Returns elements occurring exactly once, preserving order. Works with unhashable items too. |
| `recursive_replace` | `recursive_replace(data, target, replacement)` | Replaces `target` everywhere inside nested lists, tuples and dict values. Dict keys are kept. Returns the same kind of structure. |
| `batch_map_replace` | `batch_map_replace(data, mapping)` | Replaces many elements at once using `{old: new}` (or pairs). Single pass, so replacement values are never mapped again. Returns the same kind of structure. |

Notes:
- `filter_data` keeps items whose condition is true. To drop matching items
  (e.g. for log cleaning), negate the condition: `filter_data(data, lambda x: not is_noise(x))`.
- Equality uses Python's `==` semantics.

## 4. Testing Methods

Unit tests live in `tests/` and cover normal, abnormal and boundary cases.
Each functional module has its own `tests/test_<module>.py` file.

Run all tests:

```
python src/main.py --mode test
```

Or with the standard library directly:

```
python -m unittest discover -s tests -v
```

## 5. Command-Line Usage

```
python src/main.py [--mode MODE] [--employee-id ID] [--name NAME] [--report-dir DIR]
```

| Option | Description |
|--------|-------------|
| `--mode all` | Default. Shows the demo, then runs tests and archives a score report. |
| `--mode demo` | Shows examples of every function. |
| `--mode test` | Runs the unit tests with verbose output. |
| `--mode score` | Runs tests, prints per-module pass rates and total score, and archives a JSON report. |
| `--employee-id` / `--id` | Identity marker stored in the report (e.g. employee number). |
| `--name` | Submitter name stored in the report. |
| `--report-dir` | Directory for archived reports (default: `reports/`). |

Exit code is `0` when all tests pass, and `1` otherwise, so the command can
be used as a CI gate.

Examples:

```
python src/main.py
python src/main.py --mode score --employee-id E1001 --name "Alice"
```

## 6. Scoring

Each `tests/test_*.py` file is treated as one module. Its pass rate is
`passed / total`. The total score is the average module pass rate multiplied
by 100, rounded to two decimals. A load error in a test file counts as a
zero score for that module.

Reports are saved to `reports/<employee_id>_<timestamp>.json`.

## 7. FAQ

**Q: `ModuleNotFoundError: No module named 'utils'`**
Run the program with `python src/main.py` from the project root, or make sure
`src/` is on `PYTHONPATH`.

**Q: Why does `compare_numbers` reject `True`/`False`?**
Booleans are integers in Python, which would silently produce misleading
comparisons. They are rejected on purpose.

**Q: Why is my score 0 for one module?**
The test file probably failed to import or contains a syntax error. Run
`python src/main.py --mode test` to see the traceback.

**Q: Does `recursive_replace` modify my input?**
No. It returns a new structure; the original data is left unchanged.

**Q: Which Python version is required?**
Python 3.10 or newer, standard library only.
