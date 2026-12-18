# Localized Data Processing and Automated Testing Platform

A standard-library-only Python 3.10 platform for running common data processing
operations locally and verifying them with automated tests. Everything is driven
from the command line, so it can be dropped into CI/CD or data pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

Run all commands from the project root (the directory that contains `src/` and `tests/`).

## 2. Project Layout

```
project-root/
├── src/
│   ├── __init__.py      Package marker
│   ├── __main__.py      Enables `python -m src`
│   ├── utils.py         Data processing functions
│   ├── scoring.py       Test discovery, pass-rate and score computation
│   ├── cli.py           Command-line interface
│   └── README.md        This document
├── tests/               Unit tests (test_*.py), one file per module
└── results/             Archived submissions (created automatically)
```

## 3. Module Description

`src/utils.py` provides six functions:

| Function | Purpose |
|----------|---------|
| `compare_numbers(a, b)` | Returns `-1`, `0` or `1`. Raises `TypeError` for non-numbers and `ValueError` for NaN. |
| `filter_data(data, condition)` | Returns a list of items for which `condition(item)` is truthy. |
| `create_adder(n)` | Returns a function `x -> x + n`. |
| `extract_unique(data)` | Returns unique elements in first-occurrence order. Works with unhashable items. |
| `recursive_replace(data, target, replacement)` | Replaces `target` throughout lists, tuples and dict values. Dict keys are unchanged. Returns the same kind of structure. |
| `batch_map_replace(data, mapping)` | Replaces each element found as a key in `mapping` (old -> new), recursively. Returns the same kind of structure. |

Inputs are never modified; new objects are returned.

`src/scoring.py` discovers tests in `tests/`, runs them, groups results by module
(the `test_<module>.py` file name), and computes:

- `passRate = passed / total` per module
- `score = passRate * 100` per module (two decimals)
- `totalScore` = average of module scores

## 4. Testing Methods

Run the full test suite and scoring:

```
python -m src score
```

Only run the unit tests with a pass/fail listing:

```
python -m src test
```

Tests can also be run directly with the standard library:

```
python -m unittest discover -s tests -t tests
```

Tests live in `tests/` and must import the modules as top-level names
(`import utils`), which the platform arranges automatically when it runs them.

## 5. Command-Line Usage

```
python -m src --help
python -m src info
python -m src demo
python -m src test    [--employee-id ID] [--name NAME]
python -m src score   [--employee-id ID] [--name NAME] [--output FILE] [--results-dir DIR] [--no-archive]
python -m src run     [--employee-id ID] [--name NAME] [--output FILE] [--results-dir DIR] [--no-archive]
```

| Command | Description |
|---------|-------------|
| `info` | Show platform name, version and supported commands. |
| `demo` | Run every data processing function on sample data and print JSON. |
| `test` | Run all unit tests; exit code `1` if any test fails or errors. |
| `score` | Run tests, print the score report, archive the submission to `results/`. |
| `run` | Demo, tests and scoring in one step; exit code `1` on any failure. |

Identity options (`--employee-id`, `--name`) are stored in the archived submission
JSON (`results/<submissionId>.json`) to support team collaboration and record keeping.
Use `--no-archive` to skip archiving and `--output FILE` to save the raw JSON report.

Exit codes: `0` on success, `1` when tests fail or error, `2` for invalid arguments.

## 6. FAQ

**Q: Why does `score` report zero tests?**
There is no `tests/` directory or it contains no `test*.py` files. Add test files named
`test_<module>.py` to `tests/`.

**Q: Can I run this in CI?**
Yes. Use `python -m src run --employee-id ... --name ...` and rely on the exit code.

**Q: Why does `compare_numbers` reject `True`/`False`?**
Booleans are a subclass of `int` in Python; they are rejected to avoid silent mistakes.

**Q: Why do `recursive_replace` results differ between `1` and `True`?**
Booleans and non-booleans are never treated as equal during replacement, so `1` is not
replaced when the target is `True`.

**Q: Where are archived results stored?**
In `results/` under the project root by default. Change it with `--results-dir`.

**Q: Python version?**
Python 3.10 or newer. Only the standard library is used.
