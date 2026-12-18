# Localized Data Processing and Automated Testing Platform

A standard-library-only Python 3.10 toolkit for common data processing operations,
with automated unit tests and local score feedback. No frontend is required; everything
runs from the command line, so it can be integrated into CI/CD or data pipelines.

## 1. Environment Setup

- Python 3.10 or newer (no third-party packages are needed).
- Run all commands from the project root (the directory that contains `src/` and `tests/`).

## 2. Module Description

Module `src/utils.py` provides:

| Function | Purpose |
| --- | --- |
| `compare_numbers(a, b)` | Returns -1, 0 or 1 for real numbers (sorting, thresholds). |
| `filter_data(data, condition)` | Keeps items for which `condition(item)` is truthy. |
| `create_adder(n)` | Returns a function `x -> x + n`. |
| `extract_unique(data)` | Removes duplicates, keeping first-occurrence order. |
| `recursive_replace(data, target, replacement)` | Replaces matching elements in nested lists, tuples and dict values. |
| `batch_map_replace(data, mapping)` | Replaces many elements at once using a dict or `(old, new)` pairs. |

Module `src/scoring.py` computes module pass rates, module scores (pass rate x 100),
and the total score (mean of module scores), and can archive reports as JSON.

Module `src/cli.py` implements the command-line interface.

## 3. Testing Methods

Unit tests live in `tests/` and cover normal, abnormal and boundary scenarios.
Each file `tests/test_<module>.py` is scored as module `<module>`.

Run the full suite and score with a single command:

```
python -m src
```

## 4. Command-Line Usage

```
python -m src [--employee-id ID] [--name NAME] [--tests-dir DIR]
              [--output FILE.json] [--demo] [--strict]
```

- `--employee-id` / `--name`: identify the submitter; they appear in the report and JSON archive.
- `--tests-dir`: use a different test directory (default `tests/`).
- `--output`: archive the score report as JSON (parent directories are created).
- `--demo`: print example results of every data processing function.
- `--strict`: exit with code 1 if any unit test fails (useful in CI).

Examples:

```
python -m src --employee-id E001 --name "Alice" --output reports/alice.json
python -m src --demo --strict
```

## 5. FAQ

**Why does `python -m src` fail with "No module named src"?**
Run the command from the project root, not from inside `src/`.

**Why is my score lower than expected?**
Open the "Failed tests" section of the report; each entry shows the test name and scenario type.

**Does the platform need network access or third-party packages?**
No. Only the Python standard library is used.

**What does the score mean?**
Each module's score is its pass rate in percent. The total score is the average of module scores (0 - 100).

**Can I use the functions from my own scripts?**
Yes: `from src.utils import compare_numbers, filter_data, create_adder, extract_unique, recursive_replace, batch_map_replace`.
