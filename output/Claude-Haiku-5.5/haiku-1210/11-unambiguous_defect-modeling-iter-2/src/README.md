# Data Processing & Automated Testing Platform

A localized, standard-library-only Python platform for common data processing
operations, automated unit testing, and local score feedback. It is driven
entirely from the command line, so it can be used in CI/CD or data pipeline
scripts.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

Run all commands from the project root (the directory that contains `src/` and `tests/`).

## 2. Project Layout

```
src/
  __init__.py     platform name and version
  utils.py        data processing functions
  scoring.py      unit test runner, pass-rate and score computation, report archiving
  cli.py          command-line entry point
  README.md       this document
tests/            unit tests (test_<module>.py), one file per module
reports/          archived score reports (created automatically)
```

## 3. Module Description

`src/utils.py` provides:

| Function | Description |
|---|---|
| `compare_numbers(a, b)` | Returns `-1`, `0` or `1`. Raises `TypeError` for non-numbers, `ValueError` for NaN. |
| `filter_data(data, condition)` | Returns a new list with items for which `condition(item)` is truthy. |
| `create_adder(n)` | Returns a function `x -> x + n`. |
| `extract_unique(data)` | Returns unique elements in first-occurrence order (works for unhashable items). |
| `recursive_replace(data, target, replacement)` | Replaces `target` in nested lists, tuples and dict values. Returns the same kind of structure. |
| `batch_map_replace(data, mapping)` | Applies a `{old: new}` mapping to all matching elements in one pass. Returns the same kind of structure. |

Matching in the replacement functions is type-strict: `1` does not match `True`.

## 4. Testing Methods

Unit tests use the standard `unittest` framework and live in `tests/`. Each
module has its own test file covering normal, abnormal and boundary cases.

Run all tests:

```
python -m unittest discover -s tests -p "test_*.py" -t tests
```

Or run them through the platform:

```
python -m src.cli test
```

## 5. Command-Line Usage

```
python -m src.cli [--employee-id ID] [--name NAME] [command]
```

| Command | Description |
|---|---|
| `all` (default) | Runs the demo, all unit tests, and local scoring. |
| `demo` | Prints the output of every function with sample data. |
| `test` | Runs all unit tests. Exit code is `1` on failure. |
| `score` | Runs local scoring, prints the report and archives it to `reports/`. |

Examples:

```
python -m src.cli
python -m src.cli --employee-id E1024 --name "Alice Zhang" score
python -m src.cli test
```

## 6. Local Scoring

`score` runs the unit tests for each scored module and computes:

- **Module pass rate** = passed tests / total tests.
- **Module score** = pass rate x 100.
- **Total score** = average of the module scores (0 to 100).
- **Overall pass rate** = all passed tests / all tests.

Each archived report in `reports/` is a JSON file that contains the submission
time, the command-line arguments, the submitter's employee ID and name, and the
full score report.

## 7. FAQ

**Q: Why is my score 0 for a module?**
The test file `tests/test_<module>.py` is missing, or it failed to import. The
report shows the reason under the module row.

**Q: The tests cannot import `utils`.**
Make sure you run commands from the project root. `scoring.py` adds `src/` to
`sys.path` automatically.

**Q: Do I need to install anything?**
No. Only the Python 3.10+ standard library is used.

**Q: Where are the reports stored?**
In the `reports/` directory at the project root. The file name includes the
employee ID and a timestamp.

**Q: Does a failing test stop scoring?**
No. `all` still runs scoring after failing tests. Its exit code is non-zero
when any test fails.
