# Data Processing & Automated Testing Platform

A standard-library-only (Python 3.10+) platform for common data processing
operations, automated unit testing and local score feedback. Everything runs
from the command line, so it can be used in CI/CD or data pipeline scripts.

## Environment setup

- Python 3.10 or newer. No third-party packages are required.
- Run all commands from the project root (the directory that contains `src/`).

## Module description

All processing functions live in `src/utils.py`:

| Function | Purpose |
|---|---|
| `compare_numbers(a, b)` | Returns `-1`, `0` or `1` for real numbers `a < b`, `a == b`, `a > b`. |
| `filter_data(data, condition)` | Returns a list with the items for which `condition(item)` is truthy. |
| `create_adder(n)` | Returns a function `add(x)` that returns `x + n`. |
| `extract_unique(data)` | Returns the unique elements in first-occurrence order. |
| `recursive_replace(data, target, replacement)` | Replaces `target` in nested lists, tuples and dict values. Returns the same kind of structure. |
| `batch_map_replace(data, mapping)` | Replaces elements found in `mapping` (old -> new) in one pass. Returns the same kind of structure. |

Other files:

- `src/scoring.py` - scoring script: runs the tests in `tests/`, computes module
  pass rates and scores, builds and saves the score report.
- `src/main.py` - command-line entry point.
- `src/__init__.py` - platform name and version.

## Testing methods

Unit tests are stored in the `tests/` directory, one file per module
(`test_compare_numbers.py`, `test_filter_data.py`, `test_create_adder.py`,
`test_extract_unique.py`, `test_recursive_replace.py`,
`test_batch_map_replace.py`).

Scoring rule: each module's score equals its pass rate multiplied by 100. The
total score is the average of the six module scores; 100 means every test passed.

## Command-line usage

```bash
# Run the scoring script (executes all tests) and print a text report
python -m src.main

# Identify the submission and output JSON
python -m src.main --employee-id E1001 --name "Alice" --format json

# Also print sample results of every processing function
python -m src.main --demo

# List the processing functions
python -m src.main --list-functions

# Do not save the report to disk
python -m src.main --no-save

# Save reports to a custom directory
python -m src.main --output-dir ./my_reports
```

Reports are saved to `reports/` by default, using the file name pattern
`score_<employee-id>_<timestamp>.<txt|json>`.

Exit status is `0` when the total score is 100 and `1` otherwise, which makes
the command suitable for CI pipelines.

## FAQ

**Why is the score 0?**
The `tests/` directory is missing or no test module could be matched to a
module name. Check that the test file names match the table in
`src/scoring.py` (`MODULE_SPECS`).

**Why does `compare_numbers` reject `True`?**
Booleans are a subclass of `int`; they are rejected to avoid silent mistakes.

**Does `recursive_replace` change my input?**
No. It always returns a new structure. Dict keys are never replaced.

**Can I run the program from another directory?**
Use `python -m src.main` from the project root, or pass the absolute path to
`src/main.py`; the script adds the project root to `sys.path` automatically.
