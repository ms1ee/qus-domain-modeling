# Localized Data Processing and Automated Testing Platform

Version 1.0.0. A standard-library-only Python platform for common data processing
operations, automated unit testing, local scoring, and command-line execution.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.
- Run every command from the project root (the directory that contains `src/` and `tests/`).

## 2. Project Layout

```
src/
  __init__.py        package marker and usage note
  __main__.py        enables `python -m src`
  platform_info.py   platform name and version
  models.py          domain model (identity, submission, pass rate, score report)
  utils.py           data processing functions
  scoring.py         local scoring script (runs tests, computes pass rates and scores)
  cli.py             command-line interface
  README.md          this document
tests/               unit tests (one test_<module>.py file per module)
```

## 3. Module Description

| Function | Purpose |
|---|---|
| `compare_numbers(a, b)` | Returns -1, 0 or 1. Raises `TypeError` for non-numbers and `ValueError` for NaN. |
| `filter_data(data, condition)` | Returns a new list with the items for which `condition(item)` is true. |
| `create_adder(n)` | Returns a function `add(x)` that returns `x + n`. |
| `extract_unique(data)` | Returns the elements occurring exactly once, keeping the original order. |
| `recursive_replace(data, target, replacement)` | Replaces `target` in nested lists, tuples and dict values. Returns the same kind as the input. |
| `batch_map_replace(data, mapping)` | Applies a dict mapping in one pass. A tuple, set or frozenset key is a group whose members all map to the value. |

All functions are in `src/utils.py` and never modify their inputs.

## 4. Testing Methods

- Unit tests live in `tests/`. Each functional module has its own test file and covers
  normal, abnormal and boundary cases.
- Run all tests with verbose output:

  ```
  python -m src test
  ```

- Local scoring: each test module's pass rate is computed; the total score is the
  average pass rate across modules on a 0-100 scale.

## 5. Command-Line Usage

```
python -m src [--employee-id ID] [--name NAME] COMMAND [options]
```

| Command | Description |
|---|---|
| `demo` | Print demonstrations of all data processing functions. |
| `test` | Run the unit tests with verbose output; exit code 1 if any test fails. |
| `score [--output PATH]` | Run the tests, print the score table and write a JSON report (default `score_report.json`). |
| `all [--output PATH]` | Run the demo and then the scoring (default when no command is given). |
| `--version` | Print the platform name and version. |

Identity options may be placed before the command or after it:

```
python -m src --employee-id E1001 --name "Alice" score --output reports/alice.json
python -m src all --employee-id E1001 --name "Alice"
```

The JSON report contains the platform information, the submission (ID, timestamp,
employee ID, name), the per-module pass statistics, the total score and the generation time.

## 6. FAQ

**Q: Why does `python -m src` fail with "No module named src"?**
Run the command from the project root, not from inside `src/`.

**Q: The tests cannot import `src.utils`.**
The scoring and test runner add the project root to `sys.path` automatically. Make sure
your test files import from `src.utils`.

**Q: What does `filter_data` keep?**
It keeps the items for which the condition returns a true value, matching the function name.
To drop items instead, negate the condition, for example `lambda x: not is_bad(x)`.

**Q: What is a group key in `batch_map_replace`?**
A tuple, set or frozenset key such as `("B", "C")` maps every member to the same value.
Because of this, tuple elements cannot be mapped directly as keys.

**Q: Where is the score report written?**
To `score_report.json` in the current directory unless `--output` is given.

**Q: A test is counted as failed even though it passed.**
Skipped tests are not counted as passed. Remove the skip or accept the lower score.
