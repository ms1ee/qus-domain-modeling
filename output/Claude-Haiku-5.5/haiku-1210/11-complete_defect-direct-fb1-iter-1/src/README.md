# Data Processing and Automated Testing Platform

A localized, standard-library-only Python 3.10 platform for common data
processing operations, with automated unit tests and local scoring. Everything
runs from the command line, so it can be plugged into CI/CD or pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

Check your version:

```
python --version
```

## 2. Project Layout

```
src/
  utils.py        Data processing functions (public API)
  scoring.py      Runs tests in tests/ and produces scores and reports
  main.py         Command-line entry point
  README.md       This document
tests/            Unit tests (test_*.py), one test class per feature
reports/          JSON score reports written by the scoring script
```

## 3. Module Description

`utils.py` provides the following functions:

| Function | Description |
|----------|-------------|
| `compare_numbers(a, b)` | Returns -1, 0 or 1. Raises `TypeError` for non-numbers and `ValueError` for NaN. |
| `filter_data(data, condition) -> list` | Returns the items for which `condition(item)` is truthy. |
| `create_adder(n) -> callable(x)` | Returns a function that adds `n` to its input. |
| `extract_unique(data) -> list` | Returns unique elements in first-occurrence order. Supports unhashable elements. |
| `recursive_replace(data, target, replacement)` | Replaces `target` throughout lists, tuples and dict values. Returns the same kind of structure. Dict keys are not modified. |
| `batch_map_replace(data, mapping)` | Replaces elements using a mapping. Keys may be single elements or `frozenset` groups. Returns the same kind of structure. |

Input data is never modified in place.

## 4. Running Tests

Run all tests and produce a score report with one command:

```
python src/main.py test
```

Or run the unittest suite directly:

```
python -m unittest discover -s tests -t tests -p "test_*.py"
```

## 5. Command-Line Usage

```
python src/main.py [--user-id ID] [--name NAME] [demo|test|all]
```

- `--user-id`: employee ID or other identifier (default `anonymous`).
- `--name`: user name (default `anonymous`).
- `demo`: runs sample executions of every function.
- `test`: runs the tests, prints a per-feature score table and total score,
  and writes a JSON report to `reports/`.
- `all` (default): runs `demo` and then `test`.

Example:

```
python src/main.py --user-id E1024 --name Alice all
```

The exit code is `0` when all tests pass and `1` otherwise, which makes it
suitable for CI pipelines.

## 6. Score Report

Each run writes `reports/score_<user-id>_<timestamp>.json` containing the user
identity, the number of passed and total tests, the total score (percentage),
and the per-feature breakdown.

## 7. FAQ

**Q: Why does `python src/main.py` fail with `ModuleNotFoundError`?**
Run the command from the project root so that `src/` is on the path. The
entry point adds `src/` to `sys.path` automatically.

**Q: Why is `compare_numbers` rejecting my input?**
Only `int` and `float` values are accepted. `bool` and strings are rejected
with `TypeError`. NaN values raise `ValueError`.

**Q: How are group keys used in `batch_map_replace`?**
Use a `frozenset` as a key, for example `{frozenset({"a", "b"}): "group"}`.
Every member of the group is replaced by the value. If the same element is
assigned two different values, a `ValueError` is raised.

**Q: Where are the reports stored?**
In the `reports/` directory at the project root. The directory is created
automatically.
