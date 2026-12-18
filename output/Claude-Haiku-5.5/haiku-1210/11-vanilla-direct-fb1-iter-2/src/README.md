# Localized Data Processing and Automated Testing Platform

A standard-library-only (Python 3.10+) platform for common data processing
operations, automated unit testing, and local score feedback. Everything runs
from the command line, so it can be plugged into CI/CD or data pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

```bash
python --version   # must be 3.10+
```

Run all commands from the project root (the directory that contains `src/` and `tests/`).

## 2. Project Layout

```
src/
  __init__.py     package marker
  __main__.py     entry point for `python -m src`
  utils.py        data processing module
  scorer.py       local scoring: runs tests and computes pass rates
  cli.py          command-line interface
  README.md       this document
tests/            unit tests (test_<module>.py), one file per module
reports/          JSON score reports written by the scorer
```

## 3. Module Description

`src/utils.py` provides:

| Function | Returns | Description |
|---|---|---|
| `compare_numbers(a, b)` | `-1 / 0 / 1` | Numeric comparison for sorting and threshold checks. Rejects non-numbers and NaN. |
| `filter_data(data, condition)` | `list` | Keeps items for which `condition(item)` is truthy. |
| `create_adder(n)` | `callable(x)` | Builds a function that returns `x + n`. |
| `extract_unique(data)` | `list` | Removes duplicates while preserving first-occurrence order. Works with unhashable items. |
| `recursive_replace(data, target, replacement)` | same kind as `data` | Replaces leaf values equal to `target` inside nested lists, tuples and dicts (dict values only; keys are kept). |
| `batch_map_replace(data, mapping)` | same kind as `data` | Single-pass batch replacement using a dict `{old: new}` or a list of `(old, new)` pairs. |

## 4. Testing Methods

- Unit tests live in `tests/` and cover normal, abnormal and boundary cases.
- Each test file is named `test_<module>.py`; the scorer groups results by module.
- Run tests directly with:

```bash
python -m src test
```

or with the standard library:

```bash
python -m unittest discover -s tests -t .
```

## 5. Command-Line Usage

General form:

```bash
python -m src [--user-id ID] [--name NAME] [--report-dir DIR] [command]
```

| Command | Action |
|---|---|
| `all` (default) | Run the demo, then tests and scoring. |
| `demo` | Print example output for every data processing function. |
| `test` | Run all unit tests with verbose output. |
| `score` | Run all unit tests and write a JSON score report. |

Examples:

```bash
python -m src
python -m src --user-id E1024 --name "Zhang Wei" score
python -m src --user-id E1024 --name "Zhang Wei" --report-dir ./reports all
```

Exit status is `0` when every test passes and `1` otherwise, so the command can
be used as a CI gate.

## 6. Score Report

The scorer prints, for each module:
- total tests, passed, failed, skipped;
- module score = passed / total × 100.

The **total score** is the mean of module scores (each module weighted equally).
The report is saved as `reports/score_<user-id>.json`, containing the identity,
timestamp, per-module details and totals.

## 7. FAQ

**Q: The scorer says "No test files found".**
A: Make sure `tests/` exists at the project root and contains files named `test_*.py`.

**Q: Imports fail when running tests.**
A: Run commands from the project root. The scorer adds both the project root and `src/` to `sys.path` automatically, so either `from src import utils` or `import utils` works.

**Q: Why does `recursive_replace` not replace a whole list or dict that equals `target`?**
A: The function replaces leaf values only; containers are always traversed. Pass a leaf value as `target` instead.

**Q: What happens with `True` and `1`?**
A: `compare_numbers` rejects booleans. In `recursive_replace` and `batch_map_replace`, values are compared with Python equality, so `True == 1`.

**Q: Does `batch_map_replace` chain replacements?**
A: No. Replacement is single-pass, so a value produced by a mapping is never mapped again.

**Q: Where do I put my identity for the report?**
A: Pass `--user-id` and `--name` before the command. They appear in the console output and the JSON report.
