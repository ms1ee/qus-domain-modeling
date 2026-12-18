# Local Data Processing and Automated Testing Platform

A standard-library-only Python 3.10 platform for common data processing,
transformation and validation operations, with automated unit tests and a
local score report. It is driven entirely from the command line, so it can be
used in CI/CD or data pipeline scripts.

## 1. Environment Setup

Requirements:

- Python 3.10 or newer
- No third-party packages are needed

Setup:

```bash
# from the project root (the directory that contains src/ and tests/)
python --version   # must print Python 3.10.x or newer
```

No installation step is required.

## 2. Project Layout

```
src/
  __init__.py     package marker
  __main__.py     entry point for `python -m src`
  utils.py        data processing functions
  models.py       platform, submitter, score and execution data models
  scoring.py      per-module test runner, pass rate and score computation
  cli.py          command-line interface
  README.md       this document
tests/            unit tests (one file per module, e.g. test_utils.py)
```

## 3. Module Description

`src/utils.py` provides six data processing functions:

| Function | Purpose |
| --- | --- |
| `compare_numbers(a, b)` | Returns `-1`, `0` or `1`. Accepts real numbers only (bools rejected); raises `ValueError` for NaN. |
| `filter_data(data, condition)` | Returns a list of items for which `condition(item)` is truthy. |
| `create_adder(n)` | Returns a function `add(x)` that returns `x + n`. |
| `extract_unique(data)` | Returns unique elements in first-occurrence order; works with unhashable items. |
| `recursive_replace(data, target, replacement)` | Replaces `target` in nested lists, tuples and dict values. Dict keys are kept. |
| `batch_map_replace(data, mapping)` | Applies a whole `{old: new}` mapping in one pass over nested data. |

`recursive_replace` and `batch_map_replace` return the same kind of structure
they receive: a list, a dict (values processed) or a single value.

`src/scoring.py` runs the unit tests of each processing module, counts passed
tests, and computes:

- `pass_rate = passed / total`
- `score = pass_rate * 100` (per module, two decimals)
- `total score = mean of module scores`

`src/models.py` contains the data classes used for reports and archives.

## 4. Testing Methods

Run all tests:

```bash
python -m unittest discover -s tests -t tests
```

Or run everything through the platform CLI (see section 5). Each module has its
own test file in `tests/`, covering normal, abnormal and boundary scenarios.

## 5. Command-Line Usage

All commands are run from the project root:

```bash
python -m src [--employee-id ID] [--name NAME] [--report-file PATH] [COMMAND]
```

Commands:

| Command | Description |
| --- | --- |
| `all` | Runs demo, unit tests and score report. This is the default. |
| `demo` | Runs the data processing functions on sample data. |
| `test` | Runs all unit tests with verbose output. |
| `score` | Prints per-module pass rates, scores and the total score. |

Options:

- `--employee-id ID` and `--name NAME` mark the submitter. Both are stored in
  the report and in the archive.
- `--report-file PATH` writes a JSON archive of the execution (status, timing,
  submitter, score report).

Examples:

```bash
# one-click full run
python -m src

# submitter identity and archived result
python -m src --employee-id E1001 --name "Alice" --report-file reports/alice.json score

# CI usage: the exit code is 0 when all tests pass, 1 otherwise
python -m src test
```

## 6. FAQ

**Q: Why does `score` report 0 for a module?**
The `tests/` directory is missing, or no test file matches the module's
pattern (for `utils`, `test_utils*.py`). Check the Details section of the report.

**Q: Why does the exit code become 1?**
At least one unit test failed or raised an error. Run `python -m src test` to
see the failing test names and messages.

**Q: Are `1` and `True` treated as the same value?**
Python equality and hashing treat them as equal, so `extract_unique` and the
replace functions do the same. Use explicit type checks in your own code if
this matters.

**Q: Does `batch_map_replace` apply mappings repeatedly?**
No. Each element is mapped at most once in a single pass, so a value that is
produced by a mapping is not mapped again.

**Q: Can I run the platform from a different directory?**
Run it from the project root so that `python -m src` can find the `src`
package and the `tests/` directory.

**Q: Which Python version is required?**
Python 3.10 or newer. Only the standard library is used.
