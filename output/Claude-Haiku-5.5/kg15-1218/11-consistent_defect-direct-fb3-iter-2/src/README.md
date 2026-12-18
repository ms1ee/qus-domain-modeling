# Data Processing and Automated Testing Platform

A standard-library-only Python 3.10 platform for common data processing
operations and automated, scored testing. It runs entirely from the command line.

## Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

```
python --version
```

## Project Layout

```
src/
  utils.py     Data processing functions
  main.py      Command-line interface (demo / test / score)
  README.md    This document
tests/         Unit tests (test_*.py), one file per module
results/       Archived score reports (created automatically)
```

## Modules

| Function | Purpose |
|----------|---------|
| `compare_numbers(a, b)` | Returns -1, 0 or 1 for numeric comparison. |
| `filter_data(data, condition)` | Returns the list of items for which `condition(item)` is true. |
| `create_adder(n)` | Returns a function `x -> x + n`. |
| `extract_unique(data)` | Returns elements occurring exactly once, in original order. |
| `recursive_replace(data, target, replacement)` | Replaces `target` in nested lists, tuples and dict values. Returns the same kind as the input. |
| `batch_map_replace(data, mapping)` | Replaces elements using a `{old: new}` dict in a single pass. Same structure handling as `recursive_replace`. |

## Command-Line Usage

Run from the project root:

```
python src/main.py demo
python src/main.py test
python src/main.py test --user-id E1001 --name "Alice"
python src/main.py score --user-id E1001 --name "Alice"
python src/main.py score --user-id E1001 --json --output-dir my_reports
python src/main.py score --no-save
```

- `demo`: prints sample results of every function.
- `test`: runs all unit tests with verbose output; exit code 0 means all passed.
- `score`: runs tests per module, prints pass rates and scores (total 100),
  and archives a JSON report in `results/` unless `--no-save` is given.
  If no identity is given in an interactive terminal, it prompts for one.

## Testing Methods

Tests live in `tests/` and cover normal, abnormal and boundary cases.
Each `test_<module>.py` file is scored as one module with an equal share of
the total score.

## FAQ

**Q: Why does `score` exit with code 1?**
At least one test failed, so the total score is below 100.

**Q: Where are reports stored?**
In `results/` by default, named `score_<user-id>_<timestamp>.json`.

**Q: Does `filter_data` keep or drop matching items?**
It keeps items for which the condition returns true. To drop matching items,
pass a condition that negates the criterion, e.g. `lambda x: not is_bad(x)`.

**Q: Can I run the code on Python 3.9 or older?**
The target is Python 3.10. Older versions are not supported.
