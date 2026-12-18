# Data Processing and Automated Testing Platform

A standard-library-only (Python 3.10+) platform for common data processing
operations, with automated unit tests and local score reporting. Everything
runs from the command line.

## Environment Setup

- Python 3.10 or newer. No third-party packages are required.
- Run all commands from the project root directory (the directory that contains `src/` and `tests/`).

## Module Description

- `src/utils.py` – data processing functions:
  - `compare_numbers(a, b)` – returns -1, 0 or 1.
  - `filter_data(data, condition)` – returns a new list with items where `condition(item)` is true.
  - `create_adder(n)` – returns a function `x -> x + n`.
  - `extract_unique(data)` – unique elements in first-occurrence order.
  - `recursive_replace(data, target, replacement)` – replaces `target` in nested lists, tuples and dict values.
  - `batch_map_replace(data, mapping)` – replaces elements according to a `{old: new}` dict, including nested structures.
- `src/scoring.py` – discovers and runs tests in `tests/`, computes per-module pass rates and total score.
- `src/cli.py` – command-line entry point.

## Testing Methods

Unit tests live in the `tests/` directory and cover normal, abnormal and boundary cases.

## Command-Line Usage

```
python -m src.cli demo                     # run all functions with sample inputs
python -m src.cli test                     # run all unit tests (verbose)
python -m src.cli score                    # run tests and print score report
python -m src.cli all                      # demo + tests + score report
```

Identity and archiving options (place before or after the command):

```
python -m src.cli --user-id E1001 --name "Alice" --archive score
python -m src.cli --archive --archive-dir reports all
```

When `--archive` is given, a JSON report is written to the archive directory
(default `reports/`) including the submitter identity, module scores and total score.

Exit code is `0` when all tests pass and `1` otherwise, so the command can be used in CI/CD.

You can also run the platform as a package: `python -m src`.

## FAQ

**Q: Why does `python src/cli.py` fail?**
Run as a module from the project root: `python -m src.cli`.

**Q: Why is a test reported as failed?**
Run `python -m src.cli test` to see the detailed traceback for each failing test.

**Q: What is the total score?**
The percentage of passed tests over all tests, reported as `Total score: X / 100`.

**Q: Does `batch_map_replace` match substrings?**
No. Only elements that exactly equal a mapping key are replaced.
