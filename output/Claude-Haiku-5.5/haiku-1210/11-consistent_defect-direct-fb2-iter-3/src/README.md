# Data Processing & Automated Testing Platform

A standard-library-only Python 3.10 platform for common data processing
operations, with automated unit tests and a local scoring script. Everything
runs from the command line.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

```
python --version
```

## 2. Project Layout

```
src/
  main.py          Command-line entry point (demo + tests + scoring)
  scoring.py       Local scoring: runs tests, computes pass rates and total score
  utils/           Data processing module
    __init__.py
    comparator.py  compare_numbers
    filters.py     filter_data
    adders.py      create_adder
    lists.py       extract_unique
    replace.py     recursive_replace, batch_map_replace
  README.md
tests/             Unit tests (one file per module, e.g. test_comparator.py)
reports/           Archived JSON score reports (created automatically)
```

## 3. Module Description

| Function | Description |
|---|---|
| `compare_numbers(a, b)` | Returns -1, 0 or 1. Raises `TypeError` for non-numbers, `ValueError` for NaN. |
| `filter_data(data, condition)` | Returns a new list of items for which `condition(item)` is true. To drop matching items, negate the condition. |
| `create_adder(n)` | Returns a function `add(x)` that returns `x + n`. |
| `extract_unique(data)` | Returns elements occurring exactly once, in original order. Works with unhashable items. |
| `recursive_replace(data, target, replacement)` | Replaces `target` everywhere inside lists, tuples and dict values. Returns the same container type. |
| `batch_map_replace(data, mapping)` | Maps each element found in the dict `mapping` to its new value in one pass. Works on lists, tuples, dict values and single values. |

## 4. Testing Methods

Run all tests from the project root:

```
python -m unittest discover -s tests -t tests -p "test_*.py"
```

Tests live in `tests/` and cover normal, abnormal and boundary cases for each module.

## 5. Command-Line Usage

Run the full pipeline (demo, tests, scoring) with one command from the project root:

```
python src/main.py --employee-id E001 --name "Alice"
```

Options:

| Option | Purpose |
|---|---|
| `--employee-id` / `--id` | Employee ID that marks the submission. |
| `--name` | Submitter name that marks the submission. |
| `--report-dir` | Directory for the JSON report (default: `reports/`). |
| `--skip-demo` | Skip the function demonstration. |
| `--skip-tests` | Skip tests and scoring. |

Run only the local scoring script:

```
python src/scoring.py
```

The script prints per-module pass rates, per-module scores and a total score
out of 100, and saves a JSON report named after the employee ID and timestamp.

The exit code of `main.py` is `0` when all tests pass and `1` otherwise, so the
command can be used directly in CI/CD pipelines.

## 6. FAQ

**Q: Why does `filter_data` keep items that match?**
The function name and interface return the items that satisfy the condition.
To remove matching items (for example, log noise), pass `lambda x: not bad(x)`.

**Q: Does `batch_map_replace` chain mappings?**
No. Each value is looked up once. If `{"a": "b", "b": "c"}` is given, `"a"` becomes `"b"`, not `"c"`.

**Q: Are input objects modified?**
No. All functions return new containers.

**Q: `compare_numbers` raised a TypeError.**
Only int and float (real numbers) are accepted. Booleans and strings are rejected.

**Q: Where are the reports saved?**
In `reports/` by default. Use `--report-dir` to change this.

**Q: Scoring shows fewer tests than expected.**
Make sure test files are named `test_*.py` inside `tests/`. An import failure is reported as an error in the `unittest.loader` group.
