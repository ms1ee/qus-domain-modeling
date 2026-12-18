# Localized Data Processing and Automated Testing Platform

Version 1.0.0. A standard-library-only Python 3.10 platform for common data processing
operations, automated unit testing, and local score feedback. It runs entirely from the
command line, so it can be integrated into CI/CD or data pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

```bash
python --version   # must be 3.10+
```

## 2. Project Layout

```
src/
  utils.py      Data processing module (6 operations)
  models.py     Domain model dataclasses (Platform, Module, User, TestRun, ModuleScore, ScoringReport, ...)
  scoring.py    Test runner, module pass-rate calculation, score report formatting
  main.py       Command-line entry point
  README.md     This guide
tests/          Unit tests (managed separately, discovered automatically)
```

## 3. Module Description

| Module | Function | Description |
|---|---|---|
| Numeric Comparator | `compare_numbers(a, b)` | Returns -1 / 0 / 1 for sorting and threshold checks. Raises `TypeError` for non-numbers, `ValueError` for NaN. |
| Conditional Filter | `filter_data(data, condition)` | Returns a new list of items for which `condition(item)` is truthy. |
| Dynamic Adder Generator | `create_adder(n)` | Returns a function `add(x)` that returns `x + n`. |
| Unique List Extractor | `extract_unique(data)` | Keeps first occurrences, preserving order. Supports unhashable items. |
| Recursive Replacer | `recursive_replace(data, target, replacement)` | Replaces `target` inside nested lists, tuples and dict values. Returns the same kind of structure; the input is not mutated. |
| Batch Mapper & Replacer | `batch_map_replace(data, mapping)` | Replaces many values at once from a dict (or iterable of pairs), in a single pass, across nested structures. |

Example:

```python
from utils import compare_numbers, filter_data, create_adder, extract_unique, recursive_replace, batch_map_replace

compare_numbers(2, 9)                              # -1
filter_data([1, 2, 3, 4], lambda x: x % 2 == 0)    # [2, 4]
create_adder(5)(10)                                # 15
extract_unique([3, 1, 3, 2, 1])                    # [3, 1, 2]
recursive_replace({"a": ["x", "x"]}, "x", "y")     # {"a": ["y", "y"]}
batch_map_replace(["a", "b"], {"a": "alpha"})      # ["alpha", "b"]
```

## 4. Testing Methods

Unit tests live in the `tests/` directory and cover normal, abnormal, and boundary cases.
Run them and generate a score report with the command line described below.

Scoring: each of the six modules is worth an equal share of 100 points. A module's score is
its pass rate multiplied by its share. The total score is the sum of the module scores.

## 5. Command-Line Usage

Run from the project root:

```bash
# Run all tests and print the score report
python src/main.py

# Submit with identity marking and archive a JSON report
python src/main.py --employee-id E1001 --name "Alice" --format json --output reports/alice.json

# Also print a demonstration of every operation
python src/main.py --demo

# Use a custom tests directory
python src/main.py --tests-dir path/to/tests
```

Options:

| Option | Description |
|---|---|
| `--employee-id` | Employee ID of the submitter. |
| `--name` | Name of the submitter. |
| `--format {text,json}` | Report format (default `text`). |
| `--output PATH` | Archive the report to a file. JSON archives also include per-test results. |
| `--tests-dir DIR` | Test directory (default `<project>/tests`). |
| `--demo` | Print a demonstration of all operations. |

Exit codes: `0` when all tests pass, `1` when any test fails or errors, `2` for usage errors such as a missing tests directory.

## 6. FAQs

**Q: Why does the report show a module with 0 tests?**
The score uses the test class name. Each module must have a test class whose name contains
its keyword (for example `TestCompareNumbers` for the Numeric Comparator).

**Q: Does the platform need extra packages?**
No. Only the Python 3.10 standard library is used.

**Q: Can I use the platform in CI?**
Yes. Use the exit code to fail a build, and `--format json --output` to archive results.

**Q: Why does `compare_numbers` reject `True` or `False`?**
Booleans are excluded on purpose, so that logic values are not silently treated as numbers.

**Q: Does `recursive_replace` modify my data?**
No. It returns a new structure of the same kind and leaves the input unchanged.
