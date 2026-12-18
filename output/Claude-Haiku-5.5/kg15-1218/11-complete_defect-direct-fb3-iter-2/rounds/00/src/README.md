# Data Processing and Automated Testing Platform

A local, standard-library-only Python 3.10 platform for common data processing
operations and automated verification through command-line tools.

## Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

Project layout:

```
src/
  __init__.py
  main.py          # command-line entry point
  scoring.py       # local scoring and reporting
  utils/__init__.py # data processing functions
  README.md
tests/             # unit tests (test_<module>.py), one file per module
reports/           # archived score reports (generated)
```

## Module Description

`utils` provides:

- `compare_numbers(a, b)`: returns -1, 0 or 1. Raises `TypeError` for non-numbers.
- `filter_data(data, condition)`: returns a list of items where `condition(item)` is true.
- `create_adder(n)`: returns a function `x -> x + n`.
- `extract_unique(data)`: removes duplicates, keeping first occurrences and original order.
- `recursive_replace(data, target, replacement)`: replaces `target` in nested lists, dicts
  (values only) and tuples; returns the same kind of structure.
- `batch_map_replace(data, mapping)`: replaces elements according to a dict of old -> new
  values, with the same nested handling.

## Testing Methods

Run all unit tests:

```
python src/main.py test
```

Tests live in `tests/` and cover normal, abnormal and boundary cases.

## Command-Line Usage

Run everything (demo, tests, scoring) with the default command:

```
python src/main.py
```

Specify identity for archiving:

```
python src/main.py --user-id E1001 --name Alice score
```

Subcommands:

- `all` (default): demo, tests and scoring.
- `demo`: print example calls.
- `test`: run unit tests with verbose output; exit code 0 on success.
- `score`: print per-module pass rates and total score, then archive a JSON report
  under `reports/` (use `--report-dir` to change the location).

Options:

- `--user-id`: employee ID used in the report file name and content.
- `--name`: user name stored in the report.
- `--report-dir`: directory for archived reports.

## Scoring

Each `tests/test_<module>.py` file is treated as one module. Module score equals
passed tests divided by total tests times 100. The total score is the mean of the
module scores.

## FAQ

**Q: Why does `compare_numbers` raise an error for strings?**
Only real numbers (excluding booleans) are accepted, to avoid silent mis-sorting.

**Q: Does `recursive_replace` modify my input?**
No. It returns a new structure; the original is untouched.

**Q: Where are reports saved?**
In `reports/` by default, named `report_<userid>_<timestamp>.json`.

**Q: A test cannot import `utils`.**
Run commands from the project root with `python src/main.py ...`; the scoring
module adds `src/` to `sys.path` automatically.
