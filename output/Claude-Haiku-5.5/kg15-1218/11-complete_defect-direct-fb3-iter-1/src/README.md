# Data Processing and Automated Testing Platform

A standard-library-only Python 3.10 platform for common data processing
operations, with automated unit tests and a local scoring script. Everything
runs from the command line, so it can be used in CI/CD or data pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer (no third-party packages required).
- Run all commands from the project root directory (the directory that contains `src/` and `tests/`).

```bash
python --version   # should print Python 3.10.x or newer
```

## 2. Module Description

The top-level module `src/utils.py` (imported as `src.utils`) provides:

| Function | Description |
|---|---|
| `compare_numbers(a, b)` | Returns `-1`, `0`, or `1` for numeric comparison. Raises `TypeError` for non-numeric input and `ValueError` for NaN. |
| `filter_data(data, condition) -> list` | Returns the items for which `condition(item)` is truthy. |
| `create_adder(n) -> callable(x)` | Returns a function that adds `n` to its argument. |
| `extract_unique(data) -> list` | Returns unique elements in first-occurrence order. |
| `recursive_replace(data, target, replacement)` | Replaces elements equal to `target` inside lists, tuples, and dict values. Returns the same kind as `data`. |
| `batch_map_replace(data, mapping)` | Maps elements through a dict of `old -> new`, recursing into lists, tuples, and dict values. Returns the same kind as `data`. |

`src/main.py` is the command-line entry point. `src/score.py` contains the
scoring logic.

## 3. Testing Methods

Unit tests live in the `tests/` directory and cover normal, abnormal, and
boundary scenarios for each module.

Run the full test suite with detailed output:

```bash
python -m src.main test
```

## 4. Command-Line Usage

```bash
# Show usage examples of the data processing functions
python -m src.main demo

# Run the demo, all tests, and print the score report
python -m src.main run --user-id E1001 --user-name "Alice"

# Only produce the score report, and archive it to a JSON file
python -m src.main score --user-id E1001 --user-name "Alice" --output reports/E1001.json

# Show help
python -m src.main --help
```

### Score Report

The score report shows, for each module:

- the number of passed tests and total tests,
- the module pass rate as a score (0–100).

The total score is the overall pass rate across all tests (0–100). Failure and
error details are listed below the table. The JSON archive contains the same
information together with the user ID, user name, and timestamp.

### Exit Codes

- `0`: all tests passed (or the demo completed).
- `1`: some tests failed, no tests were found, or the tests directory is missing.

## 5. FAQs

**Q: Why does `python src/main.py` fail with an import error?**
Run the module as a package from the project root with `python -m src.main ...`
so that the `src` package can be imported.

**Q: The score report says the tests directory is missing.**
Make sure you run commands from the project root and that `tests/` exists there.

**Q: Why is `compare_numbers` raising `TypeError`?**
Only `int` and `float` real numbers are accepted. `bool` values and strings are rejected.

**Q: Does `recursive_replace` modify my input?**
No. Containers are rebuilt, so the original structure is left unchanged.

**Q: Are replacement values processed again?**
No. Both `recursive_replace` and `batch_map_replace` apply a single pass, so inserted values are not replaced again.

**Q: How do I integrate this into CI?**
Use `python -m src.main run --user-id $CI_JOB_ID --output report.json` and
check the exit code. A non-zero exit code means the run did not fully pass.
