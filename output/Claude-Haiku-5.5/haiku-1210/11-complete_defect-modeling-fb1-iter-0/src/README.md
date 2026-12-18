# Local Data Processing and Automated Testing Platform

A standard-library-only Python 3.10 platform for common data processing
operations, automated unit testing, and local score feedback. No frontend is
required; everything runs from the command line.

## Environment Setup

- Python 3.10 or newer (no third-party packages needed).
- Run all commands from the project root directory (the directory containing `src/` and `tests/`).

## Module Description

`src/utils.py` is the Data Processing Module and provides:

| Function | Description |
|----------|-------------|
| `compare_numbers(a, b)` | Returns -1, 0, or 1 for real numbers a vs. b. |
| `filter_data(data, condition)` | Returns a list of items satisfying `condition`. |
| `create_adder(n)` | Returns a function `x -> x + n`. |
| `extract_unique(data)` | Returns unique elements in first-occurrence order. |
| `recursive_replace(data, target, replacement)` | Replaces `target` in nested lists, tuples, and dict values. |
| `batch_map_replace(data, mapping)` | Maps elements through a `{old: new}` dictionary, recursively. |

Other files:

- `src/cli.py` - command-line entry point.
- `src/scoring.py` - local scoring script (pass rates, module scores, total score, reports).
- `src/__init__.py` - platform metadata.

## Testing Methods

Unit tests live in the `tests/` directory (files named `test_utils*.py` for the utils module).

- Run all tests: `python -m src.cli test`
- Run tests through unittest directly: `python -m unittest discover -s tests -t .`

## Command-Line Usage

```
python -m src.cli run   --employee-id E001 --name "Alice"   # tests + score report
python -m src.cli test                                      # unit tests only
python -m src.cli score --format json --employee-id E001    # score report only
python -m src.cli score --no-write                          # do not save report file
python -m src.cli demo                                      # example function calls
```

Options for `run` and `score`:

- `--employee-id` / `--name`: identity marking for archiving and collaboration.
- `--format {text,json}`: console output format.
- `--output-dir DIR`: where JSON reports are saved (default `reports/`).
- `--no-write`: skip saving the report file.

Exit code is `0` when all tests pass, and `1` otherwise. This makes the tool suitable for CI/CD pipelines.

## Scoring

Each module's score is `passed / tests_run * 100`, where skipped and failed or
erroring tests are not counted as passed. The total score is the average of
module scores (each module weighted equally), out of 100.

## FAQ

**Q: The report shows 0 tests run.**
A: Make sure you run commands from the project root and that test files exist in `tests/` matching `test_utils*.py`.

**Q: `ModuleNotFoundError: No module named 'src'`.**
A: Run commands from the project root using `python -m ...`.

**Q: Why is `compare_numbers` raising TypeError?**
A: Only real numbers (int, float, Fraction, Decimal-compatible real types) are accepted; booleans and strings are rejected.

**Q: Where are reports stored?**
A: In `reports/` by default, named `score_<identity>_<timestamp>.json`.
