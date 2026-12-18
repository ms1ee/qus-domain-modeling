# Local Data Processing and Automated Testing Platform

A standard-library-only Python 3.10 platform for implementing and verifying
common data processing operations from the command line.

## 1. Environment Setup

- Python 3.10 or newer (no third-party packages required).
- Run every command from the project root (the directory that contains `src/` and `tests/`).

```
python --version
```

## 2. Project Layout

```
src/
  __init__.py          package marker
  __main__.py          entry point for `python -m src`
  cli.py               command-line interface and submission archiving
  platform_info.py     Platform, CommandLineInterface and UserIdentity descriptors
  scoring.py           test runner, per-module pass rates and total score
  utils.py             data processing functions
  README.md            this document
tests/                 unit tests (test_utils.py, ...)
results/               archived submission records (created automatically)
```

## 3. Module Description

`src/utils.py` provides the data processing module:

| Function | Purpose |
|----------|---------|
| `compare_numbers(a, b)` | Returns -1, 0 or 1. Raises `TypeError` for non-numbers, `ValueError` for NaN. |
| `filter_data(data, condition)` | Returns a new list with the items for which `condition` is truthy. |
| `create_adder(n)` | Returns a function `f(x)` that returns `x + n`. |
| `extract_unique(data)` | Returns elements that occur exactly once, keeping original order. |
| `recursive_replace(data, target, replacement)` | Replaces `target` in nested lists, tuples and dict values. Returns the same kind of object. |
| `batch_map_replace(data, mapping)` | Applies a dict, or a list of dict groups applied in order, to the data. Returns the same kind of object. |

Notes:
- `filter_data` keeps items whose condition is true. To drop items matching a
  rule, negate the condition, e.g. `filter_data(logs, lambda l: "DEBUG" not in l)`.
- Dicts are processed by value only; keys are never replaced.
- Inputs are never mutated; new containers are returned.

## 4. Testing Methods

Unit tests live in `tests/` and use the standard `unittest` framework. Each
functional module has its own test file covering normal, abnormal and
boundary scenarios.

Run all tests directly:

```
python -m unittest discover -s tests -t tests
```

## 5. Command-Line Usage

One-click execution (demo, tests, scoring and archiving):

```
python -m src
```

Subcommands:

| Command | Action |
|---------|--------|
| `python -m src demo` | Print demonstrations of every function. |
| `python -m src test` | Run all unit tests. Exit code 0 if all pass, otherwise 1. |
| `python -m src score` | Run tests, print per-module pass rates and total score, archive the result. |
| `python -m src all` | Run demo, tests and scoring. This is the default. |

Identity marking (optional, works with every command):

```
python -m src --employee-id E1001 --name "Alice" score
python -m src score --employee-id E1001 --name "Alice"
python -m src score --output-dir custom_results
```

## 6. Scoring

Each module's pass rate is the number of passing tests divided by the number
of tests for that module. The total score is the average of the module pass
rates, scaled to 0-100. Each submission is archived as a JSON file
`results/submission_<id>.json` containing the identity, platform information,
score report and every test case result.

## 7. FAQ

**Q: The tests fail with `ModuleNotFoundError: src`.**
Run the commands from the project root, not from inside `src/` or `tests/`.

**Q: No test cases are reported.**
Make sure the `tests/` directory exists at the project root and contains
files named `test_*.py`.

**Q: Why does `python -m src` return exit code 1?**
At least one unit test failed. Run `python -m src test` to see which ones.

**Q: Does `compare_numbers` accept strings?**
No. It accepts real numbers only and raises `TypeError` otherwise.

**Q: Where are the submission records stored?**
In `results/` by default, or in the directory given with `--output-dir`.
