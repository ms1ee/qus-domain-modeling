# Localized Data Processing & Automated Testing Platform

Version 1.0.0

A standard-library-only Python platform for common data processing operations,
with automated unit tests and a local scoring script. Everything runs from the
command line, so it can be used in CI/CD or data pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

```bash
python --version   # must be 3.10+
```

Run all commands from the repository root.

## 2. Project Layout

```
src/
  main.py            Command-line entry point
  utils.py           Data processing functions
  scoring.py         Local scoring script and submission archive
  README.md          This guide
  tests/             Unit tests (one file per functional module)
  submissions/       Archived score reports (created automatically)
```

## 3. Module Description

| Module | Function | Purpose |
|---|---|---|
| Numeric Comparator | `compare_numbers(a, b)` | Returns -1 / 0 / 1 for sorting and threshold checks. |
| Conditional Filter | `filter_data(data, condition)` | Keeps items for which `condition(item)` is truthy. |
| Dynamic Adder Generator | `create_adder(n)` | Returns a function `x -> x + n`. |
| Unique List Extractor | `extract_unique(data)` | Removes duplicates, keeping first occurrences in order. |
| Recursive Replacer | `recursive_replace(data, target, replacement)` | Replaces `target` inside nested lists, tuples and dict values. |
| Batch Mapper & Replacer | `batch_map_replace(data, mapping)` | Replaces many values at once using an `old -> new` mapping. |

Error handling:
- Non-numeric arguments to numeric functions raise `TypeError`.
- `compare_numbers` raises `ValueError` for NaN.
- `filter_data` raises `TypeError` for a non-callable condition or non-iterable data.
- `batch_map_replace` raises `TypeError` if `mapping` is not a dict-like object.

## 4. Testing Methods

Unit tests live in `src/tests/` and cover normal, abnormal and boundary cases.

Run all tests:

```bash
python src/main.py test
```

Run a single module's tests with the standard library:

```bash
cd src
python -m unittest tests/test_compare_numbers.py
```

## 5. Command-Line Usage

```bash
python src/main.py info                 # platform info and command list
python src/main.py run                  # run every function with demo inputs
python src/main.py test                 # run all unit tests
python src/main.py score                # run tests, print score report
python src/main.py all                  # run + test + score
```

Tag and archive a submission with your identity:

```bash
python src/main.py score --employee-id E1001 --name "Alice"
python src/main.py all --employee-id E1001 --name "Alice" --archive-dir ./my_archive
```

Options:

| Option | Meaning |
|---|---|
| `--employee-id` | Employee ID. When given, the score report is archived. |
| `--name` | Submitter name. Requires `--employee-id`. |
| `--archive-dir` | Archive location (default `src/submissions`). |

Exit codes: `test` and `all` return 1 if any test fails; other successful
commands return 0.

## 6. Scoring

- Each of the six modules is worth an equal share of 100 points.
- A module's pass rate is `passed / tests run`; its score is `pass rate × max score`.
- Skipped, failed and erroring tests do not count as passed.
- Archived submissions are stored in `src/submissions/<timestamp>_<employeeId>/`
  as `score_report.json` (identity and results) and `score_report.txt`.

## 7. FAQ

**Q: Why does `python src/main.py test` fail with an import error?**
Run the command from the repository root so that `src/` is added to the
path. The `main.py` script adds `src/` automatically.

**Q: My score is 0 for one module.**
Check that the matching file exists in `src/tests/` (for example
`test_filter_data.py`) and that it imports `utils` correctly.

**Q: Are `1` and `True` treated as the same value?**
In `extract_unique` and `batch_map_replace`, Python's hashing rules apply, so
`1`, `1.0` and `True` are considered equal as dictionary keys. In
`recursive_replace`, booleans are kept distinct from numbers.

**Q: Does `recursive_replace` modify my input?**
No. It returns a new structure of the same kind.

**Q: Are dict keys replaced?**
No. `recursive_replace` and `batch_map_replace` process dict values only.

**Q: Where are submissions stored?**
In `src/submissions/` by default, or in the directory given by `--archive-dir`.

**Q: Can I use this in CI?**
Yes. Use `python src/main.py all` and check the exit code.
