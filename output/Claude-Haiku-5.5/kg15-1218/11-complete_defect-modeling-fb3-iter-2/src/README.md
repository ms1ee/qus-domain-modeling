# Localized Data Processing and Automated Testing Platform

A standard-library-only Python 3.10 platform for common data processing
operations, automated unit testing, and local score feedback. It is driven
entirely from the command line, so it can be used in CI/CD or data pipeline
scripts.

## 1. Environment Setup

- Python 3.10 or newer (no third-party packages required).
- Run all commands from the project root directory (the folder containing `src/` and `tests/`).

```bash
python --version   # should print Python 3.10.x or newer
```

## 2. Project Layout

```
src/
  __init__.py        package marker
  __main__.py        enables `python -m src`
  utils.py           data processing functions
  submission.py      user identity and submission records
  scoring.py         module test execution, scoring and report generation
  main.py            command-line interface
  README.md          this document
tests/               unit tests (one file per module: test_<module>.py)
reports/             generated score reports (JSON)
```

## 3. Module Description

| Module (scoring name) | Function | Purpose |
|---|---|---|
| `numeric_comparator` | `compare_numbers(a, b)` | Returns -1, 0 or 1 for numeric comparison. Raises `TypeError` for non-numbers and `ValueError` for NaN. |
| `conditional_filter` | `filter_data(data, condition)` | Returns a new list of items for which `condition(item)` is true, order kept. |
| `dynamic_adder` | `create_adder(n)` | Returns a function `add(x)` that returns `x + n`. |
| `unique_extractor` | `extract_unique(data)` | Returns first occurrences of each element in original order. |
| `recursive_replacer` | `recursive_replace(data, target, replacement)` | Replaces `target` at any depth inside lists, tuples and dict values. Returns the same kind of data. |
| `batch_mapper` | `batch_map_replace(data, mapping)` | Replaces many values at once using a `{old: new}` dict, recursively. Returns the same kind of data. |

Matching for replacement functions is strict: a value matches only when it has
the same type and is equal (so `1` does not match `True` or `1.0`). Input data
is never mutated.

Each module is scored with its own test file `tests/test_<module>.py`.

## 4. Testing Methods

Run all unit tests:

```bash
python -m src.main test
python -m src.main test -v        # verbose output
```

Or use the standard library directly:

```bash
python -m unittest discover -s tests -t tests
```

Test files cover normal, abnormal and boundary scenarios for each module.

## 5. Command-Line Usage

```bash
python -m src.main                                   # demo + tests + scoring
python -m src.main all --employee-id E001 --name "Alice"
python -m src.main demo                              # show function examples
python -m src.main test                              # run unit tests only
python -m src.main score --employee-id E001 --name "Alice" --report-dir reports
```

Options:

- `--employee-id`: employee ID of the submitter, stored in the report.
- `--name`: name of the submitter, stored in the report.
- `--report-dir`: directory for JSON score reports (default `reports/`).
- `-v, --verbose`: verbose unit test output.

Exit codes: `all` and `test` return `0` when every unit test passes and `1`
otherwise, which makes them usable in CI. `score` returns `0` after writing
the report.

## 6. Scoring

- The total score is 100 points, split equally among the six modules.
- A module's score equals its share multiplied by its pass rate
  (passed tests / total tests). Skipped and failing tests do not earn points.
- Each run prints a per-module table and writes a JSON report containing the
  run ID, submission ID, submitter identity, module scores and total score.

## 7. FAQ

**Q: Why does a module score 0?**
A: Its test file `tests/test_<module>.py` is missing, or all of its tests fail
or cannot be imported. Run `python -m src.main test -v` to see details.

**Q: Where are reports saved?**
A: In `reports/` by default. Use `--report-dir` to change the location.

**Q: Can I run without an employee ID?**
A: Yes. The submission is then recorded as anonymous.

**Q: Does the platform need internet access or extra packages?**
A: No. It uses only the Python standard library.

**Q: Why does `1` not match `True` in replacements?**
A: Replacement uses strict type-and-value matching to avoid accidental
replacement of booleans or floats with integers.
