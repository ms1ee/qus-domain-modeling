# Data Processing & Automated Testing Platform

A standard-library-only Python 3.10 toolkit for common data processing
operations, with automated unit tests and local scoring. Everything runs from
the command line, so it can be dropped into CI/CD or pipeline scripts.

## Environment Setup

- Python 3.10 or newer. No third-party packages are required.
- Run commands from the project root directory.

## Module Description

`src/utils.py` provides:

| Function | Purpose |
|---|---|
| `compare_numbers(a, b)` | Returns -1, 0 or 1 for real numbers. |
| `filter_data(data, condition)` | Keeps items for which `condition(item)` is true. |
| `create_adder(n)` | Returns a function `x -> x + n`. |
| `extract_unique(data)` | Removes duplicates, keeping first-occurrence order. |
| `recursive_replace(data, target, replacement)` | Replaces matching leaves in nested lists, tuples and dict values. |
| `batch_map_replace(data, mapping)` | Replaces leaves in one pass using a `{old: new}` mapping. |

`src/scoring.py` runs the tests grouped by module and computes pass rates and
a total score (0-100).

`src/main.py` is the command-line entry point.

## Testing Methods

Unit tests live in `tests/` and use `unittest`, covering normal, abnormal and
boundary cases.

## Command-Line Usage

```
python src/main.py                              # demo + scoring
python src/main.py demo                         # show function examples
python src/main.py test                         # run unit tests (verbose)
python src/main.py score --id E1001 --name "Alice"
python src/main.py score --no-report            # score without saving a file
```

Scoring prints a per-module table and the total score. Reports are saved as
JSON in `reports/` (use `--report-dir` to change this). The exit code is `0`
when all tests pass and `1` otherwise.

## FAQ

**Why does `python src/main.py` fail to import `utils`?**
Run it with a Python 3.10+ interpreter from the project root. The script adds
`src/` to `sys.path` automatically.

**How is the total score computed?**
Each module's score is `passed / total * 100`, where skipped tests count as not
passed. The total is the average of the module scores.

**Does `extract_unique` treat `1` and `1.0` as the same element?**
Yes. Uniqueness follows Python equality.

**Why are `recursive_replace` and `batch_map_replace` leaf-based?**
Only non-container values are replaced. Lists, tuples and dicts are traversed
and keep their type. Dict keys are never changed.
