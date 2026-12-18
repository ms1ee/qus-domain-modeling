# Localized Data Processing & Automated Testing Platform

Version 1.0.0

A standard-library-only Python platform for running common data processing operations
locally, verifying them with automated unit tests, and getting a local score report.
Everything is driven from the command line, so it can be dropped into CI/CD or data pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

Run all commands from the project root (the directory that contains `src/` and `tests/`):

```bash
cd <project-root>
python --version   # should print Python 3.10.x or newer
```

## 2. Project Layout

```
<project-root>/
├── src/
│   ├── __init__.py      # package marker
│   ├── __main__.py      # enables `python -m src`
│   ├── main.py          # command-line entry point
│   ├── app_info.py      # platform name, version and description
│   ├── scoring.py       # local scoring script (pass rates and scores)
│   ├── utils.py         # data processing operations
│   └── README.md        # this document
├── tests/               # unit tests (one file per module, test_*.py)
└── reports/             # archived score reports (created automatically)
```

## 3. Module Description

All operations live in `src/utils.py`.

| Operation | Function | Description |
|-----------|----------|-------------|
| Numeric Comparator | `compare_numbers(a, b)` | Returns -1, 0 or 1. Raises `TypeError` for non-numbers (bool excluded) and `ValueError` for NaN. |
| Conditional Filter | `filter_data(data, condition)` | Returns the items for which `condition(item)` is true, preserving order. |
| Dynamic Adder Generator | `create_adder(n)` | Returns a function `add(x)` that computes `x + n`. |
| Unique List Extractor | `extract_unique(data)` | Returns first-occurrence unique elements, preserving order. Works with unhashable items too. |
| Recursive Replacer | `recursive_replace(data, target, replacement)` | Replaces `target` at any depth in lists, tuples and dict values. Returns the same kind of structure. |
| Batch Mapper & Replacer | `batch_map_replace(data, mapping)` | Replaces each element found in the `mapping` dict, at any depth. Returns the same kind of structure. |

## 4. Testing Methods

Unit tests are stored in `tests/`. Each functional module has its own test class named
`Test<Operation>`, for example:

| Module | Test class |
|--------|-----------|
| Numeric Comparator | `TestCompareNumbers` |
| Conditional Filter | `TestFilterData` |
| Dynamic Adder Generator | `TestCreateAdder` |
| Unique List Extractor | `TestExtractUnique` |
| Recursive Replacer | `TestRecursiveReplace` |
| Batch Mapper & Replacer | `TestBatchMapReplace` |

Test methods should cover normal, abnormal and boundary scenarios. The scoring script
infers the scenario type from the method name:

- names containing `boundary` or `edge` are counted as **boundary**;
- names containing `abnormal`, `error`, `invalid`, `raise` or `fail` are counted as **abnormal**;
- all other names are counted as **normal**.

Run the unit tests directly with:

```bash
python -m unittest discover -s tests -t tests -v
```

## 5. Command-Line Usage

```bash
# One-click: run the demo, all unit tests and the scoring script
python -m src

# Run unit tests only (exit code 1 if any test fails)
python -m src test

# Run the data processing demo only
python -m src demo

# Score with identity marking and a custom report path
python -m src --employee-id E1001 --name "Alice" --output reports/alice.json score

# Full run with identity marking
python -m src --employee-id E1001 --name "Alice" all

# Show version
python -m src --version
```

Options:

| Option | Meaning |
|--------|---------|
| `--employee-id` | Employee ID stored in the report and used in the default file name. |
| `--name` | User name stored in the report. |
| `--output` | Path of the JSON score report. Defaults to `reports/score_<employeeId>_<timestamp>.json`. |

Commands: `all` (default), `demo`, `test`, `score`.

## 6. Score Report

The scoring script runs every test in `tests/`, groups results by module and computes:

- `pass_rate` = passed tests / total tests of the module;
- `score` = `pass_rate * 100`, rounded to two decimals;
- `total_score` = the average of all module scores.

The report is printed as a table and saved as JSON. It contains the platform name and
version, employee ID, user name, generation time, per-module results, scenario breakdown and total score.

## 7. FAQ

**Q: `python -m src` says a module cannot be found.**
Run the command from the project root, the directory that contains `src/`.

**Q: The score is 0 for a module.**
The scoring script found no tests for that module. Check that the test class name matches
the convention in section 4 and that the file name starts with `test` (for example `test_utils.py`).

**Q: Why does `compare_numbers(True, 1)` raise an error?**
Booleans are rejected on purpose so that flags are not silently treated as numbers.

**Q: Does `recursive_replace` change the input?**
No. It builds and returns new lists, tuples and dicts. Dict keys are never replaced.

**Q: Is a report required for CI?**
No. Use `python -m src test` for a pass/fail exit code. The `score` command always exits with 0.

**Q: Which Python version is required?**
Python 3.10 or newer. Only the standard library is used.
