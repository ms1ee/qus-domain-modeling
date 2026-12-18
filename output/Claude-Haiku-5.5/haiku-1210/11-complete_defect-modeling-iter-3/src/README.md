# Data Processing & Automated Testing Platform

A local, standard-library-only Python 3.10 platform for common data processing
operations, with automated unit tests and a local score report.

## 1. Environment Setup

- Python 3.10 or newer (no third-party packages required).
- Place the project so that the layout is:

```
project-root/
  src/        # source code (this directory)
  tests/      # unit tests (test_*.py)
  reports/    # generated score reports (created automatically)
```

Run all commands from the project root.

## 2. Module Description

Module `src/utils.py` provides:

| Function | Description |
|---|---|
| `compare_numbers(a, b)` | Returns -1, 0 or 1. Accepts int/float only (bool rejected); NaN raises `ValueError`. |
| `filter_data(data, condition) -> list` | Keeps items for which `condition(item)` is truthy. |
| `create_adder(n) -> callable(x)` | Returns a function computing `x + n`. |
| `extract_unique(data) -> list` | Removes duplicates, keeping first occurrences in order. |
| `recursive_replace(data, target, replacement)` | Replaces `target` in nested lists, tuples and dict values; returns the same kind. |
| `batch_map_replace(data, mapping)` | Applies one or more groups of `{old: new}` mappings; returns the same kind. |

`mapping` for `batch_map_replace` may be a dict of groups
(`{"group": {old: new}}`, applied in order) or a single flat dict.

Module `src/scoring.py` runs the tests in `tests/`, computes the pass rate of each
module (six modules, each worth 100/6 points), and saves a JSON report.

Module `src/cli.py` implements the command-line interface.

## 3. Testing Methods

Tests live in `tests/` and use `unittest`. Test method names should include the
module function name (for example `test_compare_numbers_negative`) so that results
are attributed to the correct module in the score report.

```
python -m unittest discover -s tests
```

## 4. Command-Line Usage

```
python -m src                      # demo + tests + score report (default "all")
python -m src run                  # demo only
python -m src test                 # unit tests only
python -m src score --employee-id E001 --name "Alice"
python -m src score --report-dir out/ --json
```

Options:

- `--employee-id ID`: submitter employee ID, stored in the report.
- `--name NAME`: submitter name, stored in the report.
- `--report-dir DIR`: where the JSON report is saved (default `reports/`).
- `--json`: print the report as JSON instead of a text table.

Exit code is `0` when all tests pass and `1` otherwise, so the command can be used in CI/CD.

## 5. Score Report

The report contains `totalScore` (0–100), `generatedAt`, `outputFormat`, the
`submitter` identity, and per-module `passedCount`, `totalCount`, `passRate` and `score`.
The file name is `score_report_<employeeId>_<timestamp>.json`.

## 6. FAQ

**Q: The score is 0 but I have tests.**
Make sure each test method name contains the module function name, and that test
files match `test_*.py` inside `tests/`.

**Q: `compare_numbers` raises TypeError.**
Only int and float values are accepted. Booleans and strings are rejected.

**Q: Why is `recursive_replace` not replacing `True` with `1`?**
Matching is type-aware, so booleans are never confused with integers.

**Q: Where are the reports stored?**
In `reports/` by default; change with `--report-dir`.

**Q: Unassigned tests?**
Tests whose names do not contain any module function name are reported but not scored.
