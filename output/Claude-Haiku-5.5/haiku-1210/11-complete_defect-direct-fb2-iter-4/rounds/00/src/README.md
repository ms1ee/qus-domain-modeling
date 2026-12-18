# Data Processing & Automated Testing Platform

A local, standard-library-only Python 3.10 toolkit for common data processing
operations, with automated tests and a local scoring script. Everything is
driven from the command line, so it can be used in CI/CD or pipeline scripts.

## Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

```
python --version
```

## Project Layout

```
src/
  utils.py    core data processing functions
  score.py    runs tests in tests/ and prints the local score report
  cli.py      one-click entry point: demo + tests + scoring
  README.md   this document
tests/        unit tests (test_*.py), managed uniformly here
```

## Module Description

`utils.py` provides:

| Function | Description |
|----------|-------------|
| `compare_numbers(a, b)` | Returns -1, 0 or 1. Raises `TypeError` for non-numeric input. |
| `filter_data(data, condition)` | Returns a new list of items for which `condition(item)` is true. |
| `create_adder(n)` | Returns a function `x -> x + n`. |
| `extract_unique(data)` | Returns first-occurrence unique items, preserving order. |
| `recursive_replace(data, target, replacement)` | Replaces `target` in nested lists, tuples and dict values. Returns the same kind. |
| `batch_map_replace(data, mapping)` | Replaces elements using an `old -> new` mapping in one pass (no chaining). Returns the same kind. |

## Running Everything

Run the demo, the tests and the score in one command from the project root:

```
python src/cli.py --id E1001 --name Alice
```

Options:

- `--id` employee ID used to mark the submission.
- `--name` submitter name.
- `--report PATH` write a JSON score report.
- `--skip-tests` only run the demo.
- `--no-demo` skip the demo.

The exit code is `0` when all tests pass and `1` otherwise, so it can be used
in CI pipelines.

## Running Tests Only

```
python src/score.py
python -m unittest discover -s tests -t tests
```

## Score Report

The report lists each test module with its passed/total count and pass rate,
followed by the overall total score (passed tests / total tests x 100).

## FAQ

**Q: Why does `import utils` fail?**
Make sure you run the scripts from the project root with `python src/cli.py`.
The scripts add `src/` to `sys.path` automatically.

**Q: Does `compare_numbers` accept strings?**
No. Only real numbers (int, float, etc.) are accepted; booleans are rejected.

**Q: How are unhashable items handled by `extract_unique`?**
They are compared by equality instead of hashing.

**Q: Is `batch_map_replace` applied recursively?**
Yes, into lists, tuples and dict values. Dict keys are never changed.

**Q: The score is below 100. What now?**
Run `python src/score.py` to see which module failed, then inspect the
failing test output with `python -m unittest discover -s tests -t tests -v`.
