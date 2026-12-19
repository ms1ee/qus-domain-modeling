# Data Processing & Automated Testing Platform

A local, standard-library-only Python platform for common data processing
operations, automated unit testing, and local score feedback. Everything is
driven from the command line, so it can be dropped into CI/CD or data
pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

```bash
python --version   # should print Python 3.10.x or newer
```

Project layout (relative to the project root):

```
src/
  utils.py      data processing functions
  scorer.py     test runner and scoring logic
  main.py       command-line entry point
  README.md     this document
tests/          unit tests (test_*.py), managed by unittest
reports/        generated score reports and submission records
```

## 2. Module Description

`src/utils.py` provides six functions:

| Function | Purpose |
| --- | --- |
| `compare_numbers(a, b)` | Returns `-1`, `0` or `1` for numeric comparison. Raises `TypeError` for non-numbers and `ValueError` for NaN. |
| `filter_data(data, condition)` | Returns a list of items for which `condition(item)` is truthy. |
| `create_adder(n)` | Returns a function `x -> x + n`. |
| `extract_unique(data)` | Returns unique elements in order of first occurrence. Works with unhashable items. |
| `recursive_replace(data, target, replacement)` | Replaces `target` everywhere in nested lists, tuples and dict values. Returns the same kind of structure. |
| `batch_map_replace(data, mapping)` | Replaces many elements at once using a dict `old -> new`, recursively over nested structures. |

`src/scorer.py` runs the unit tests, groups results by module and function,
and computes pass rates and scores (each module carries an equal share of
100 points).

`src/main.py` is the command-line entry point.

## 3. Testing Methods

Unit tests live in `tests/` and use the standard `unittest` framework. Each
functional module should have its own `test_<module>.py` file covering normal,
abnormal and boundary scenarios. Tests import from `src/`, so run them through
the platform command (which adds `src/` to the import path) or set
`PYTHONPATH=src`.

Run the tests directly with unittest:

```bash
PYTHONPATH=src python -m unittest discover -s tests -p "test_*.py" -v
```

## 4. Command-Line Usage

All commands are run from the project root.

```bash
python src/main.py                       # same as "all"
python src/main.py demo                  # demonstrate every function
python src/main.py test                  # run all unit tests
python src/main.py score                 # run tests and write a score report
python src/main.py all                   # demo + tests + score
```

Identity and output options (accepted before or after the command):

```bash
python src/main.py score --employee-id E1001 --name "Alice Zhang"
python src/main.py all --employee-id E1001 --name "Alice Zhang" --output-dir reports
```

Each invocation writes a `submission_<employeeId>_<timestamp>.json` record to
the output directory, containing the user identity, timestamp, command text
and environment information. A `score` run also writes a
`score_<employeeId>_<timestamp>.json` report containing module pass rates,
per-function results, per-test results and the total score (0-100).

Exit codes: `0` when everything succeeds, `1` when any test fails or errors
or the tests directory is missing.

## 5. FAQ

**Q: The score is 0 and the report says the tests directory was not found.**
A: Create a `tests/` directory in the project root containing `test_*.py`
files, then re-run `python src/main.py score`.

**Q: Why is my employee ID shown as `anonymous`?**
A: Pass `--employee-id` (and optionally `--name`) on the command line.

**Q: Where are the reports stored?**
A: In `reports/` by default. Change the location with `--output-dir`.

**Q: `compare_numbers` raised `TypeError`.**
A: Only `int` and `float` values (excluding `bool`) are accepted.

**Q: How does `recursive_replace` treat dictionary keys?**
A: Only values are processed; keys are left unchanged.

**Q: Does `batch_map_replace` map the replacement values again?**
A: No. The mapping is applied in a single pass, so a value that is itself a
key in the mapping is not replaced a second time.

**Q: Which Python version is required?**
A: Python 3.10 or newer, using only the standard library.
