# Localized Data Processing and Automated Testing Platform

A standard-library-only Python 3.10 platform that provides common data
processing operations and a local automated test and scoring workflow.
It is driven entirely from the command line, so it can be wired into CI/CD
or data pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

```bash
python --version   # should print Python 3.10.x or newer
```

Run all commands from the project root directory (the directory that
contains `src/` and `tests/`).

## 2. Project Layout

```
src/
  __init__.py      package marker
  __main__.py      enables `python -m src`
  utils.py         data processing module
  scoring.py       unit test runner, module pass rates, total score
  cli.py           command-line interface, submission and identity handling
  README.md        this document
tests/             unit tests (one file per module, e.g. test_utils.py)
```

## 3. Module Description

### `src/utils.py` – Data Processing Module

| Function | Signature | Description |
|---|---|---|
| `compare_numbers` | `compare_numbers(a, b) -> int` | Returns `-1`, `0` or `1`. Raises `TypeError` for non-numeric input and `ValueError` for NaN. |
| `filter_data` | `filter_data(data, condition) -> list` | Keeps items for which `condition(item)` is truthy. |
| `create_adder` | `create_adder(n) -> callable(x)` | Returns a function that adds `n` to a numeric `x`. |
| `extract_unique` | `extract_unique(data) -> list` | Removes duplicates while keeping first-occurrence order. Works with unhashable items too. |
| `recursive_replace` | `recursive_replace(data, target, replacement)` | Replaces `target` in nested lists, tuples and dict values. Dict keys are not changed. Returns the same kind of structure. |
| `batch_map_replace` | `batch_map_replace(data, mapping)` | Applies a `{old: new}` mapping to every matching element in one pass (no chained replacement). Same return kind as input. |

### `src/scoring.py` – Local Scoring

- Discovers and runs all tests in `tests/` using the standard `unittest` framework.
- Groups results by module (test module `test_<module>.py` belongs to `<module>`).
- Classifies each test as `normal`, `abnormal` or `boundary` based on its name
  (names containing `boundary`/`edge` are boundary, containing `abnormal`/`error`/
  `invalid`/`exception`/`fail` are abnormal, otherwise normal).
- Computes per-module pass rates and a total score on a 0–100 scale.

### `src/cli.py` – Command-Line Interface

- Runs the function demo, the test suite, or both.
- Accepts identity information (`--employee-id`, `--name`) that is attached to
  each submission for team collaboration and result archiving.
- Produces text or JSON output and can archive the JSON result to a directory.

## 4. Testing Methods

Run the full workflow (demo + tests + score):

```bash
python -m src
```

Run only the unit tests and scoring:

```bash
python -m src test
```

Run the unit tests directly with the standard library:

```bash
python -m unittest discover -s tests -t tests
```

Test naming conventions used by the scorer:

- `test_<module>.py` for module test files (e.g. `test_utils.py`).
- Include `boundary`, `abnormal`/`error`/`invalid` in test method names so the
  scenario type is classified correctly.

## 5. Command-Line Usage

```
python -m src [run|demo|test] [options]

positional:
  run       demo + tests + score (default)
  demo      execute the function demo only
  test      execute unit tests and print the score report only

options:
  --employee-id ID     employee ID of the submitter
  --name NAME          name of the submitter
  --format {text,json} output format (default: text)
  --tests-dir DIR      test directory (default: tests/)
  --archive-dir DIR    store the JSON result of the run in DIR
```

Examples:

```bash
python -m src --employee-id E1001 --name "Alice Zhang"
python -m src test --format json
python -m src test --archive-dir reports/
```

Exit codes:

- `0` – total score is 100 (all tests passed).
- `1` – at least one test failed or was skipped, or no tests were found.

## 6. CI/CD Integration

Add the following step to your pipeline:

```bash
python -m src test --format json --archive-dir artifacts/
```

The pipeline fails automatically when the exit code is non-zero.

## 7. FAQ

**Q: The score is 0.00 and there are no tests listed.**
A: The tests directory was not found. Make sure `tests/` exists in the project
root, or pass `--tests-dir` with the correct path.

**Q: Why does `python -m src` fail with `No module named src`?**
A: Run the command from the project root directory, not from inside `src/`.

**Q: How is the total score calculated?**
A: `total score = 100 × passed tests / total tests`, rounded to two decimals.

**Q: Are skipped tests counted?**
A: Yes, as not passed. Skipped and unexpectedly successful tests lower the score.

**Q: Does `recursive_replace` change dictionary keys?**
A: No. Only values are processed; keys are kept unchanged.

**Q: Can `batch_map_replace` replace a value with another value that is also in the mapping?**
A: No. Replacements are applied in a single pass, so chained replacements do not occur.

**Q: What does `create_adder` accept?**
A: Only numeric (`int` or `float`, not `bool`) values for both `n` and the argument `x`.
