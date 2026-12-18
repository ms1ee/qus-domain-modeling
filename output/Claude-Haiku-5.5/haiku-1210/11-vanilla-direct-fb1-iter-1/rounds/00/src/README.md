# Data Processing & Automated Testing Platform

A standard-library-only (Python 3.10+) toolkit for common data processing
operations, with automated tests and local scoring.

## Environment Setup

- Python 3.10 or newer. No third-party packages are required.
- Run commands from the project root directory.

## Module Description

`src/utils.py` provides:

| Function | Description |
|---|---|
| `compare_numbers(a, b)` | Returns -1/0/1 for real numbers. |
| `filter_data(data, condition)` | Returns items for which `condition(item)` is truthy. |
| `create_adder(n)` | Returns a function `x -> x + n`. |
| `extract_unique(data)` | Removes duplicates, keeping first-occurrence order. |
| `recursive_replace(data, target, replacement)` | Replaces matching values in nested lists/tuples/dicts (dict values only). |
| `batch_map_replace(data, mapping)` | Replaces many values at once using a dict mapping (single pass). |

`src/scorer.py` discovers the tests in `tests/`, computes per-module pass rates
and an overall total score (mean of module scores).

`src/main.py` is the command-line entry point.

## Testing Methods

Run the scoring script directly:

```
python src/scorer.py
```

It prints a per-module table and the total score; exit code is 0 only when all tests pass.

## Command-Line Usage

```
python src/main.py --id E1001 --name "Alice"
python src/main.py --id E1001 --name "Alice" --report-json reports/alice.json
python src/main.py --skip-demo        # only run tests and scoring
python src/main.py --skip-tests       # only run the function demo
```

Options:

- `--id`: employee / submitter ID, recorded in the report.
- `--name`: submitter name, recorded in the report.
- `--report-json PATH`: save the score summary and identity as JSON.
- `--skip-demo`: skip the function demonstration.
- `--skip-tests`: skip unit tests and scoring.

## FAQ

**Q: Why does `compare_numbers` raise `TypeError`?**
Only real numbers (int/float, excluding bool) are accepted. Pass numeric values.

**Q: Why does `compare_numbers` raise `ValueError`?**
NaN has no defined ordering, so comparisons with NaN are rejected.

**Q: Does `recursive_replace` change dictionary keys?**
No. Only dictionary values are processed.

**Q: Does `batch_map_replace` chain replacements?**
No. Each element is replaced at most once per call.

**Q: The scorer reports a module as failing after an import error. Why?**
Import errors are recorded as failed tests; fix the import in the test file or
ensure the project root is the working directory.
