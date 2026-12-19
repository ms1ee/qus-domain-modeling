# Local Data Processing and Automated Testing Platform

A standard-library-only (Python 3.10+) platform for common data processing
operations, automated unit testing, and local score reporting. Everything is
driven from the command line, so it can be used in CI/CD or data pipelines.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

Project layout (relative to the project root):

```
src/      source code (main.py, utils.py, scoring.py, README.md)
tests/    unit tests (test_<module>.py)
reports/  archived score reports (created automatically)
```

## 2. Module Description

`utils.py` provides the data processing functions:

| Function | Purpose |
|----------|---------|
| `compare_numbers(a, b)` | Returns -1, 0, or 1. Raises `TypeError` for non-numbers and `ValueError` for NaN. |
| `filter_data(data, condition)` | Keeps items for which `condition(item)` is truthy. |
| `create_adder(n)` | Returns a function `x -> x + n`. |
| `extract_unique(data)` | Removes duplicates, preserving first-seen order. |
| `recursive_replace(data, target, replacement)` | Replaces `target` at every nesting level; returns the same kind of structure. Dict values are processed; keys are kept. |
| `batch_map_replace(data, mapping)` | Replaces many elements at once using a dict `old -> new`. |

`scoring.py` runs the tests, computes module pass rates and scores, and writes
a JSON report. `main.py` is the command-line entry point.

## 3. Testing Methods

Tests live in `tests/` and are named `test_<module>.py`. Each module's pass
rate is the share of its tests that pass; the module score is the pass rate
times 100. The total score is the mean of module scores.

## 4. Command-Line Usage

Run from the project root:

```
python src/main.py demo                                   # example calls
python src/main.py test                                   # run unit tests
python src/main.py score --employee-id E001 --name "Alice" # tests + scored report
python src/main.py all   --employee-id E001 --name "Alice" # everything in one command
python src/main.py --help
```

Identity options (`--employee-id`, `--name`) default to `anonymous` and are
stored in every generated report, which is saved to
`reports/score_<submissionId>.json`.

The `test` and `all` commands exit with code 0 when all tests pass and 1
otherwise, which makes them suitable for CI pipelines.

## 5. FAQ

**Q: Why does `compare_numbers` reject `True` or `False`?**
Booleans are a subclass of `int` in Python. They are rejected to avoid
accidental comparisons.

**Q: Does `extract_unique` keep `1` and `True` as separate items?**
Yes. Booleans are treated as distinct from numbers.

**Q: Are input structures modified by the replace functions?**
No. New lists, tuples, and dicts are returned.

**Q: A module shows a 0 score. Why?**
Either it has no tests in `tests/`, or all of its tests failed or were skipped.

**Q: Where are the reports stored?**
In the `reports/` directory at the project root, one JSON file per run.
