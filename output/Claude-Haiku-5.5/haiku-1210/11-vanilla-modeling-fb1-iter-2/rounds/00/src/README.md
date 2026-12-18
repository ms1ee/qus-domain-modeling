# Localized Data Processing and Automated Testing Platform

A standard-library-only Python 3.10 platform for common data processing
operations, automated unit testing, and local score feedback. Everything is
driven from the command line, so it can be used in CI/CD or pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

Run all commands from the project root (the directory that contains `src/`
and `tests/`).

## 2. Module Description

All data processing functions live in `src/utils.py`:

| Function | Description |
| --- | --- |
| `compare_numbers(a, b)` | Returns -1, 0 or 1. Rejects non-numeric input and NaN. |
| `filter_data(data, condition)` | Returns a list of items for which `condition(item)` is truthy. |
| `create_adder(n)` | Returns a function `add(x)` that returns `x + n`. |
| `extract_unique(data)` | Removes duplicates while keeping first-occurrence order. |
| `recursive_replace(data, target, replacement)` | Replaces `target` inside nested lists, tuples and dict values. |
| `batch_map_replace(data, mapping)` | Replaces many values at once using an old -> new mapping. |

Other files:

- `src/scoring.py`: runs the tests per functional module, computes pass
  rates and scores, and writes a JSON report.
- `src/cli.py`: command-line entry point.
- `src/__main__.py`: allows `python -m src`.

## 3. Testing Methods

Unit tests belong in `tests/`, one file per functional module, named:

- `test_compare_numbers.py`
- `test_filter_data.py`
- `test_create_adder.py`
- `test_extract_unique.py`
- `test_recursive_replace.py`
- `test_batch_map_replace.py`

Each file should cover normal, abnormal and boundary scenarios.

Run the tests directly with:

```
python -m unittest discover -s tests -t tests
```

## 4. Command-Line Usage

```
python -m src                      # same as "all"
python -m src demo                 # run example calls of all functions
python -m src test                 # run all unit tests
python -m src score -e E1001 -n "Alice"           # run tests and save a score report
python -m src all -e E1001 -n "Alice" -o ./out    # demo + tests + scoring
python -m src score --no-save      # score without writing a JSON file
python -m src --version
```

- `-e/--employee-id` and `-n/--name` identify the submitter; they are stored
  in the report.
- `-o/--output-dir` sets the report directory (default: `reports/`).
- The `test` and `all` commands return a non-zero exit code when any test
  fails, which makes them suitable for CI pipelines.

Score reports are JSON files named
`score_<employeeId>_<timestamp>_<submissionId>.json`. Each report contains the
total score (0-100), the per-module pass rates and scores, and the submission
details. Each module's score is its pass rate times 100. The total score is the
equal-weighted average of the module scores.

## 5. FAQ

**Q: Why does a module score 0?**
A: Either its test file is missing from `tests/`, or it contains no tests.
Check the file name against the list in Section 3.

**Q: Why does `compare_numbers` raise `TypeError` for `True`?**
A: Booleans are rejected on purpose so that they are not silently treated as
the numbers 0 and 1.

**Q: Are `1` and `1.0` duplicates for `extract_unique`?**
A: Yes. They are equal and hash the same, so only the first one is kept.

**Q: Do replacements in `batch_map_replace` chain?**
A: No. The mapping is applied in a single pass, so a replacement value is never
mapped again.

**Q: Where are the reports stored?**
A: In `reports/` under the project root, unless `--output-dir` is given.
