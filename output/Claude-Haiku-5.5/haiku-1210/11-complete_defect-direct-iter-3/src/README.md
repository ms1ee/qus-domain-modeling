# Data Processing and Automated Testing Platform

A local, standard-library-only platform for common data processing operations,
with automated tests and local score feedback. It is fully driven by the command
line, so it can be used in CI/CD pipelines and data pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

```bash
python --version   # should print Python 3.10.x or newer
```

Project layout (relative to the project root):

```
src/
  utils.py        data processing functions
  scoring.py      local scoring logic
  main.py         command-line entry point
  README.md       this document
tests/            unit tests (test_*.py), managed centrally here
```

## 2. Module Description

`src/utils.py` provides:

| Function | Description |
|---|---|
| `compare_numbers(a, b)` | Returns `-1`, `0`, or `1`. Raises `TypeError` for non-numbers and `ValueError` for NaN. |
| `filter_data(data, condition) -> list` | Returns items for which `condition(item)` is truthy. |
| `create_adder(n) -> callable(x)` | Returns a function that adds `n` to `x`. |
| `extract_unique(data) -> list` | Returns unique elements in order of first occurrence. Works with unhashable items. |
| `recursive_replace(data, target, replacement)` | Replaces `target` in nested lists, tuples and dict values. Returns the same kind of structure. Dict keys are not changed. |
| `batch_map_replace(data, mapping)` | Replaces elements using a dict of `old -> new` in nested structures. Single-pass; dict keys are not changed. |

Notes:
- `bool` values are not treated as numbers and are not equal to `1`/`0` in replacement matching.
- The input data is never modified; new objects are returned.

`src/scoring.py` discovers all `tests/test_*.py` files, runs each test case,
counts passes per module, and computes:
- Module score = passed / total × 100 (two decimals).
- Total score = mean of module scores (two decimals).

## 3. Testing Methods

Run all unit tests:

```bash
python src/main.py test
```

Or directly with unittest from the project root:

```bash
python -m unittest discover -s tests -p "test_*.py" -t tests
```

Tests cover normal, abnormal, and boundary scenarios for each function.

## 4. Command-Line Usage

General form:

```bash
python src/main.py [--employee-id ID] [--name NAME] [COMMAND] [options]
```

| Command | Purpose |
|---|---|
| (none) / `all` | Run demo, unit tests, and scoring. Default. |
| `run` | Run a demo of the data processing functions. |
| `test` | Run all unit tests (exit code 0 on success, 1 on failure). |
| `score [--output FILE] [--tests-dir DIR]` | Run tests and print the score report. Optionally write JSON. |

Examples:

```bash
# One-click execution of everything
python src/main.py

# Identify the submitter and archive the score report
python src/main.py --employee-id 1001 --name "Alice" score --output reports/alice.json

# Use in CI: non-zero exit code when tests fail
python src/main.py test || exit 1
```

The identity given by `--employee-id` and `--name` is printed at startup,
shown in the score report, and stored in the JSON output.

## 5. FAQ

**Q: Why does `python src/main.py test` fail with an import error?**
A: Make sure you run commands from the project root and that `tests/` exists.
The test files import `utils` from `src/`, which `main.py` adds to `sys.path` automatically.
If you run tests with a custom runner, add `src/` to `PYTHONPATH`.

**Q: Why is `score` reporting `anonymous`?**
A: You did not pass `--name` / `--employee-id`. These are optional global options and must come before the command.

**Q: Does `compare_numbers` accept strings?**
A: No. It raises `TypeError` for non-real numbers, including `bool`.

**Q: How are nested dictionary keys handled by `recursive_replace` and `batch_map_replace`?**
A: Only values are processed. Keys are returned unchanged.

**Q: Where are the JSON reports stored?**
A: Only where you specify with `--output`. Parent directories are created automatically.

**Q: My Python version is older than 3.10.**
A: The platform is designed for Python 3.10+. Upgrade the interpreter before running.
