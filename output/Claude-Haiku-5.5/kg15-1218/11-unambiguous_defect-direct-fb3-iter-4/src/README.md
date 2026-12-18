# Data Processing & Automated Testing Platform

A localized, standard-library-only Python platform for common data processing
operations, with automated unit tests and local score feedback. It is driven
entirely from the command line, so it can be integrated into CI/CD or data
pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

```bash
python --version   # should print Python 3.10+
```

## 2. Project Layout

```
src/
  main.py            Command-line entry point
  scoring.py         Local scoring: runs tests per module, computes scores
  utils/
    __init__.py      Top-level exports
    comparison.py    compare_numbers, create_adder
    filtering.py     filter_data
    unique.py        extract_unique
    replacement.py   recursive_replace, batch_map_replace
  README.md
tests/               Unit tests (test_<module>.py), one file per module
```

## 3. Module Description

| Function | Description |
|---|---|
| `compare_numbers(a, b)` | Returns `-1`, `0` or `1` for numeric comparison. Raises `TypeError` for non-numbers and `ValueError` for NaN. |
| `filter_data(data, condition)` | Returns a list of items for which `condition(item)` is truthy, preserving order. |
| `create_adder(n)` | Returns a function `add(x)` that returns `x + n`. |
| `extract_unique(data)` | Returns unique elements in first-occurrence order. Unhashable items are supported. |
| `recursive_replace(data, target, replacement)` | Replaces `target` inside nested lists, tuples and dict values. Returns the same kind as the input. |
| `batch_map_replace(data, mapping)` | Maps every value found in the `mapping` dict across nested structures. Dict keys are not changed. |

## 4. Running Tests

Run the unit tests directly with the standard library:

```bash
python -m unittest discover -s tests -v
```

## 5. Command-Line Usage

Run everything (demo, tests and scoring) with one command from the project root:

```bash
python src/main.py --user-id E1001 --name "Alice"
```

Options:

| Option | Meaning |
|---|---|
| `--user-id ID` | Employee ID or other identifier, printed in the report. |
| `--name NAME` | User name, printed in the report. |
| `--no-demo` | Skip the data processing demo. |
| `--no-tests` | Skip unit tests and scoring. |
| `--report PATH` | Also write a JSON score report to `PATH` for archiving. |

Exit code is `0` when all tests pass and `1` otherwise, which makes the tool
suitable for CI pipelines.

Example with a report:

```bash
python src/main.py --user-id E1001 --name "Alice" --report reports/E1001.json
```

## 6. Scoring

Each `tests/test_<module>.py` file is treated as one module. Its score is
`passed / total * 100`, where skipped tests do not count as passed. The total
score is the average of all module scores.

## 7. FAQ

**Q: `ModuleNotFoundError: No module named 'utils'`?**
Run the tests and scripts from the project root as shown above. The scripts
add `src/` to `sys.path` automatically.

**Q: Why does a module score 0?**
Either the test file failed to import (the error is shown under the module row)
or no tests were found in it.

**Q: Why is `True` not treated as `1` in `recursive_replace`?**
Booleans are compared strictly so that `True` and `1` are distinct values.

**Q: Why does `compare_numbers` reject strings?**
The function is meant for numeric business logic only; passing non-numbers
raises `TypeError` so that bad data is caught early.

**Q: Where are the reports stored?**
Only when `--report PATH` is given. Otherwise results are printed to stdout.
