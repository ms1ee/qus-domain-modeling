# Data Processing and Automated Testing Platform

A localized, command-line driven platform for common data processing operations
and automated verification. It uses only the Python 3.10 standard library and
requires no graphical interface, so it fits well into CI/CD or data pipelines.

## Layout

```
project/
├── src/
│   ├── utils.py      # Data processing functions
│   ├── scoring.py    # Test runner and score calculation
│   ├── main.py       # Command-line entry point
│   └── README.md     # This document
└── tests/            # Unit tests (test_<module>.py)
```

## Environment Setup

1. Install Python 3.10 or newer. No third-party packages are needed.
2. Clone or copy the project directory.
3. Verify the interpreter: `python --version`.

## Module Description

`src/utils.py` provides:

| Function | Description |
|---|---|
| `compare_numbers(a, b)` | Returns -1, 0, or 1. Raises `TypeError` for non-numeric input and `ValueError` for NaN. |
| `filter_data(data, condition)` | Returns a list of items for which `condition(item)` is truthy. |
| `create_adder(n)` | Returns a function `x -> x + n`. |
| `extract_unique(data)` | Returns the first occurrence of each element, keeping original order. Works with unhashable items too. |
| `recursive_replace(data, target, replacement)` | Replaces `target` in nested lists, tuples, and dict values. Dict keys are left unchanged. Returns the same container kind. |
| `batch_map_replace(data, mapping)` | Maps every matching element using a dict `mapping` in one pass across nested lists, tuples, and dict values. Returns the same container kind. |

Booleans are treated distinctly from integers (`True` does not match `1`).

## Testing Methods

Unit tests live in `tests/` and are named `test_<module>.py` (for example,
`tests/test_utils.py`). They cover normal, abnormal, and boundary cases.

Run all tests directly with the standard library:

```
python -m unittest discover -s tests -p "test_*.py"
```

## Command-Line Usage

All actions are run through `src/main.py`:

```
python src/main.py                 # demo + tests + score (default "all")
python src/main.py demo            # run the function demo only
python src/main.py test            # run unit tests only
python src/main.py score           # run tests and print the score report
```

Identity and archiving options:

```
python src/main.py score --user-id E1001 --user-name "Alice" --output reports/E1001.json
```

- `--user-id` (alias `--id`): employee ID or other identifier.
- `--user-name` (alias `--name`): user's name.
- `--output`: path of a JSON file to archive the score report.

The exit code is `0` when all tests pass and `1` otherwise, which makes the
command suitable for CI pipelines.

## Score Report

The scoring step reports, for each module:

- number of tests passed and total tests,
- pass rate and module score (0–100).

The total score equals the percentage of all tests that passed. The JSON report
contains `user_id`, `user_name`, `timestamp`, `modules`, `total_tests`,
`passed_tests`, and `total_score`.

## FAQ

**Q: The score is 0 and "No tests were discovered" is printed.**
A: Make sure the `tests/` directory exists at the project root and that test
files are named `test_*.py`.

**Q: Tests fail with `ImportError: No module named 'utils'`.**
A: Tests need `src/` on the import path. Running through `src/main.py` or
adding `src` to `PYTHONPATH` resolves this, e.g.
`PYTHONPATH=src python -m unittest discover -s tests`.

**Q: Why does `compare_numbers` raise on strings?**
A: Only real numbers are accepted, so that comparison errors are caught early
rather than producing misleading orderings.

**Q: Does `recursive_replace` modify my input?**
A: No. It returns new containers and leaves the original data unchanged.

**Q: Can `batch_map_replace` map dict keys?**
A: No, only values are mapped. Keys are preserved to keep the structure stable.
