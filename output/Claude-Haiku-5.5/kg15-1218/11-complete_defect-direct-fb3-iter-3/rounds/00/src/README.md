# Data Processing and Automated Testing Platform

A local, standard-library-only platform for common data processing operations,
with automated tests and a local score report. It is driven entirely by the
command line so it can be used in CI/CD or data pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

```bash
python --version   # should print Python 3.10.x or newer
```

## 2. Project Layout

```
src/
  utils.py      # data processing functions
  scoring.py    # test discovery, execution and score calculation
  main.py       # command-line entry point
  README.md     # this document
tests/
  test_*.py     # unit tests, one file per functional module
```

## 3. Module Description

| Function | Description |
|---|---|
| `compare_numbers(a, b)` | Returns -1, 0 or 1. Accepts int/float only; raises `TypeError` otherwise and `ValueError` for NaN. |
| `filter_data(data, condition)` | Returns a new list of items for which `condition(item)` is truthy. |
| `create_adder(n)` | Returns a function `adder(x)` that returns `x + n`. |
| `extract_unique(data)` | Returns unique elements in first-occurrence order. Works with unhashable items too. |
| `recursive_replace(data, target, replacement)` | Replaces `target` at any depth in lists, tuples, and dict values. Dict keys are kept. Returns the same kind as the input. |
| `batch_map_replace(data, mapping)` | Maps each element found as a key in `mapping` (a dict) to its value, recursively. Returns the same kind as the input. |

All functions return new objects and do not mutate their inputs.

## 4. Running Tests

Run all unit tests directly with unittest:

```bash
python -m unittest discover -s tests -t . -v
```

Or use the scoring script (see section 6), which runs every `tests/test_*.py`
file and reports pass rates.

## 5. Command-Line Usage

```bash
# Run demo, tests and scoring in one command
python src/main.py

# Mark the submission with identity information
python src/main.py --name "Alice" --id E1001

# Only run the demo
python src/main.py --mode demo

# Only run tests and scoring
python src/main.py --mode test

# Archive the result as JSON
python src/main.py --name "Alice" --id E1001 --report reports/result.json
```

Options:

| Option | Meaning |
|---|---|
| `--name` | Submitter name, printed in the report and saved in JSON. |
| `--id` | Submitter identifier such as an employee ID. |
| `--mode` | `all` (default), `demo`, or `test`. |
| `--tests-dir` | Directory containing `test_*.py` files (default: `tests/`). |
| `--report` | Optional path to write a JSON report. |

The process exits with code `0` when all tests pass, and `1` otherwise.

## 6. Scoring

- Each `tests/test_<module>.py` file is treated as one functional module.
- Module score = passed tests / total tests × 100.
- Total score = passed tests across all modules / total tests × 100.
- Skipped tests are not counted as passed.

## 7. FAQ

**Q: `ModuleNotFoundError: No module named 'utils'`?**
Run scripts from the project root, or make sure `src/` is on `PYTHONPATH`.
`main.py` and `scoring.py` add `src/` to the path automatically.

**Q: Why does `compare_numbers` reject `True`?**
`bool` is a subclass of `int`. Rejecting it prevents accidental comparisons.

**Q: Why are `1` and `1.0` treated as duplicates in `extract_unique`?**
The function uses Python equality, so they compare equal.

**Q: No tests are reported?**
Check that the `tests/` directory exists and that files are named `test_*.py`.

**Q: How do I use the exit code in CI?**
A non-zero exit code means at least one test failed or no tests were found.
