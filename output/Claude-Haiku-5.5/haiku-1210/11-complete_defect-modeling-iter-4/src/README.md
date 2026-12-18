# Localized Data Processing and Automated Testing Platform

A standard-library-only Python 3.10 platform for common data processing
operations, with automated unit tests and local score feedback. Everything is
driven from the command line, so it can be integrated into CI/CD or data
pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer (no third-party packages required).
- Run all commands from the project root (the directory that contains `src/` and `tests/`).

## 2. Module Description

| Module | Purpose |
| --- | --- |
| `src/utils.py` | Data processing functions (see below) |
| `src/scoring.py` | Test execution, per-module scoring, report generation |
| `src/cli.py` | Command-line entry point |

Functions in `src/utils.py`:

- `compare_numbers(a, b)` - returns `-1`, `0` or `1`.
- `filter_data(data, condition)` - returns a new list of items satisfying `condition`.
- `create_adder(n)` - returns a function `x -> x + n`.
- `extract_unique(data)` - removes duplicates while keeping first-occurrence order.
- `recursive_replace(data, target, replacement)` - replaces `target` in nested lists, tuples and dict values.
- `batch_map_replace(data, mapping)` - replaces each element found in the `mapping` dict, recursively.

## 3. Testing Methods

Unit tests live in the `tests/` directory and cover normal, abnormal and
boundary scenarios for each module. Each test module is named `tests/test_<module>.py`.

- Run all tests: `python -m src test`
- Run tests with unittest directly: `python -m unittest discover -s tests -t tests`

## 4. Command-Line Usage

```
python -m src info
python -m src demo
python -m src test
python -m src score --employee-id E1001 --name "Alice"
python -m src all   --employee-id E1001 --name "Alice"
```

| Command | Description |
| --- | --- |
| `info` | Show platform name, version, runtime and modules |
| `demo` | Print examples of every function |
| `test` | Run all unit tests (exit code 0 on success, 1 on failure) |
| `score` | Run tests, print per-module and total scores, save JSON report |
| `all` | Run demo, then the score report |

Identity options `--employee-id` and `--name` are optional and are recorded in
the score report file name and content and in `reports/command_log.jsonl`.

## 5. Scoring

- Each test module is worth an equal share of 100 points.
- A module's score is its pass rate multiplied by its share.
- Failed, erroneous and skipped tests count as not passed.
- Reports are saved to `reports/score_<employee-id>_<timestamp>.json`.

## 6. FAQ

**Q: `ModuleNotFoundError: No module named 'src'`**
Run commands from the project root, not from inside `src/`.

**Q: `score` returned exit code 1.**
At least one test failed, or no tests were discovered. Run `python -m src test` to see details.

**Q: `compare_numbers` raises an error for my input.**
Only real numbers are accepted (booleans and NaN are rejected).

**Q: Where are the reports stored?**
In the `reports/` directory under the project root.
