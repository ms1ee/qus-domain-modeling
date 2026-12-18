# Localized Data Processing & Automated Testing Platform

Version 1.0.0

A standard-library-only Python platform for running common data processing
operations locally, verifying them with automated unit tests, and obtaining a
local quality score. Everything is driven from the command line, so it can be
plugged into CI/CD or data pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

```bash
python --version   # should print Python 3.10.x or newer
```

## 2. Project Layout

```
src/
  utils.py      # data processing module (all operations)
  scoring.py    # local scoring script (pass rates, scores, report)
  main.py       # command-line entry point
  README.md     # this document
tests/          # unit tests (test_*.py), one file per module
reports/        # generated score reports and submission records
```

## 3. Module Description

`src/utils.py` provides the following functions:

| Function | Signature | Description |
|----------|-----------|-------------|
| Numeric comparator | `compare_numbers(a, b)` | Returns -1, 0 or 1. Raises `TypeError` for non-numeric input. |
| Conditional filter | `filter_data(data, condition) -> list` | Keeps items for which `condition(item)` is true. |
| Dynamic adder | `create_adder(n) -> callable(x)` | Returns a function that adds `n` to its argument. |
| Unique extractor | `extract_unique(data) -> list` | Removes duplicates, keeping first-occurrence order. |
| Recursive replacer | `recursive_replace(data, target, replacement)` | Replaces `target` inside lists, tuples and dict values. Returns the same kind of structure. |
| Batch mapper | `batch_map_replace(data, mapping)` | Replaces many values at once using a dict of `old -> new`, in a single pass. |

Dict keys are never replaced. Invalid arguments raise `TypeError`.

`src/scoring.py` runs every `tests/test_*.py` file separately, computes for each
module the number of passed tests, the pass rate (passed / total) and a score
(pass rate × 100, two decimals). The total score is the average of the module
scores. Reports are written as JSON files to `reports/`.

## 4. Testing Methods

Run the whole test suite:

```bash
python src/main.py --mode test
```

Or with the standard library directly:

```bash
python -m unittest discover -s tests -v
```

Each module should have independent unit tests covering normal, abnormal and
boundary cases.

## 5. Command-Line Usage

One-click execution (demo + tests + scoring):

```bash
python src/main.py --employee-id E001 --name "Alice"
```

Options:

| Option | Description |
|--------|-------------|
| `--employee-id ID` | Employee ID of the submitter, stored in the submission record and score report. |
| `--name NAME` | Name of the submitter. |
| `--mode {all,demo,test,score}` | `all` (default) runs demo, tests and scoring; `demo` prints examples; `test` runs unit tests; `score` runs scoring only. |
| `--version` | Print the platform version. |

Local scoring only:

```bash
python src/scoring.py --employee-id E001 --name "Alice"
```

The exit code of `main.py` is `0` when all tests pass and `1` otherwise, which
makes it suitable for CI pipelines.

## 6. Output Files

- `reports/score_report_<timestamp>.json` – module statistics, total score,
  employee identity and generation time.
- `reports/submissions.json` – list of submission records (submission ID,
  timestamp, identity, mode).

## 7. FAQ

**Q: Why does the test mode report "Tests directory not found"?**
The `tests/` directory must exist at the project root, next to `src/`.

**Q: A module shows a score of 0.00 with an error message.**
The test file could not be loaded (for example, a syntax or import error).
Run `python -m unittest discover -s tests -v` to see the full traceback.

**Q: Are skipped tests counted as passed?**
No. Skipped tests are counted separately and do not contribute to the pass count.

**Q: Which Python version is required?**
Python 3.10 or newer. Only the standard library is used.

**Q: Can I run the platform without a submitter identity?**
Yes. `--employee-id` and `--name` are optional; missing values are recorded as empty.
