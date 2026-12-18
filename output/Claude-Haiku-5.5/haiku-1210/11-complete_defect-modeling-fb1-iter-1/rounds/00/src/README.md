# Data Processing & Automated Testing Platform

A localized, standard-library-only Python 3.10 platform for common data
processing operations, automated unit testing and local score feedback.
No frontend is required; everything runs from the command line.

## 1. Environment Setup

- Python 3.10 or newer (no third-party packages needed).
- Clone or copy the project so that the layout is:

```
project-root/
  src/      # source code (utils.py, scoring.py, cli.py)
  tests/    # unit tests (test_<module>.py)
  reports/  # generated score reports (created automatically)
```

## 2. Module Description

| Module | Function | Purpose |
|---|---|---|
| `src/utils.py` | `compare_numbers(a, b)` | Returns -1 / 0 / 1 for numeric comparison |
| `src/utils.py` | `filter_data(data, condition)` | Filters a list with a custom condition |
| `src/utils.py` | `create_adder(n)` | Builds an adder function `x -> x + n` |
| `src/utils.py` | `extract_unique(data)` | Order-preserving de-duplication |
| `src/utils.py` | `recursive_replace(data, target, replacement)` | Replaces values in nested structures |
| `src/utils.py` | `batch_map_replace(data, mapping)` | Batch old -> new mapping over nested data |
| `src/scoring.py` | `run_scoring(...)` | Runs per-module tests, computes scores, writes JSON report |
| `src/cli.py` | command-line entry point | Demo, tests, scoring, or all of them |

Container handling: `recursive_replace` and `batch_map_replace` accept a list,
a dict (only values are processed, keys are kept) or a single value, and return
the same kind of object. Tuples are supported as well.

## 3. Testing Methods

Unit tests live in `tests/` and cover normal, abnormal and boundary cases.
Run them with:

```
python src/cli.py test
```

## 4. Command-Line Usage

```
python src/cli.py demo                                   # sample runs of all functions
python src/cli.py test                                   # run all unit tests
python src/cli.py score                                  # per-module scores + JSON report
python src/cli.py all --employee-id E1001 --name Alice   # everything in one command
```

Identity options `--employee-id` and `--name` are optional; they are stored
in the generated report (`reports/score_<identity>_<timestamp>.json`) to
support team collaboration and result archiving.

Scoring: each functional module's score equals its test pass rate times 100.
The total score is the equal-weight average of all module scores.

Exit codes: `0` on success, `1` when tests fail, `2` for invalid usage.

## 5. FAQ

**Q: Why does a module score 0?**
A: Its test file is missing from `tests/` or no test cases were discovered.
The report shows a note for that module.

**Q: Can I run the tests in CI?**
A: Yes. `python src/cli.py test` returns a non-zero exit code on any failure.

**Q: Which Python version is required?**
A: Python 3.10 or newer, standard library only.

**Q: Where are reports stored?**
A: In the `reports/` directory at the project root, as JSON files.
