# Data Processing and Automated Testing Platform

A standard-library-only Python 3.10 platform for common data processing
operations, automated unit testing, and local score feedback. It is fully
command-line driven, so it can be integrated into CI/CD or data pipelines.

## Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

```
python --version
```

Run all commands from the project root directory.

## Module Description

`src/utils.py` provides:

- `compare_numbers(a, b)`: returns -1, 0 or 1. Raises `TypeError` for non-numeric input and `ValueError` for NaN.
- `filter_data(data, condition)`: returns a new list of the items for which `condition(item)` is true.
- `create_adder(n)`: returns a function `add(x)` that returns `x + n`.
- `extract_unique(data)`: returns the elements that occur exactly once, in original order. Works with unhashable elements too.
- `recursive_replace(data, target, replacement)`: replaces leaf values equal to `target` inside lists, tuples and dict values (dict keys are untouched). Returns the same kind of structure.
- `batch_map_replace(data, mapping)`: replaces leaf values using a `{old: new}` dictionary in a single pass. Returns the same kind of structure.

`src/scoring.py` runs the unit tests in `tests/`, computes per-module pass rates and a total score, and can save a JSON report.

`src/main.py` is the command-line entry point.

## Testing Methods

Unit tests live in the `tests/` directory and are named `test_<module>.py`.
They cover normal, abnormal and boundary scenarios.

Run the tests:

```
python src/main.py test
```

## Command-Line Usage

```
python src/main.py demo
python src/main.py test
python src/main.py score --employee-id E001 --name "Alice"
python src/main.py score --employee-id E001 --name "Alice" --output reports/E001.json
python src/main.py all --employee-id E001 --name "Alice"
```

Options:

- `--employee-id`: employee ID used to mark the submission.
- `--name`: user name used to mark the submission.
- `--tests-dir`: custom tests directory (default: `tests/`).
- `--output`: path of a JSON file to store the score report.

Exit code is 0 on success and 1 when tests fail (for `test`).

## FAQ

**Q: `filter_data` says both "retain" and "drop". Which behavior is implemented?**
A: The function retains items for which the condition returns true. To drop
matching items, pass a negated condition, for example
`filter_data(data, lambda x: not is_bad(x))` or
`filter_data(data, lambda x: not is_bad(x))` with the inverse predicate.

**Q: `tests/` is not found.**
A: Run commands from the project root, or pass `--tests-dir` explicitly.

**Q: Why does `compare_numbers` reject strings?**
A: Only `int` and `float` values (excluding `bool`) are accepted so that
comparisons never silently succeed on mixed types.

**Q: How do I run the tests in CI?**
A: Use `python src/main.py test`; the exit code is non-zero if any test fails.
