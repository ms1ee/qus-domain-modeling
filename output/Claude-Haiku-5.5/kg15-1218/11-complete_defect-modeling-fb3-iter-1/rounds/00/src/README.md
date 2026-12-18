# Localized Data Processing and Testing Platform

## Environment setup

- Python 3.10 or newer. No third-party packages are required (standard library only).
- Run all commands from the project root directory.

## Module description

- `src/utils.py` - data processing functions:
  - `compare_numbers(a, b)` returns -1, 0 or 1.
  - `filter_data(data, condition)` returns a list of items satisfying `condition`.
  - `create_adder(n)` returns a function `x -> x + n`.
  - `extract_unique(data)` returns first-occurrence unique items in original order.
  - `recursive_replace(data, target, replacement)` replaces values in nested structures.
  - `batch_map_replace(data, mapping)` maps many values at once using a dict.
- `src/scoring.py` - local scoring script: runs tests, computes module pass rates and scores, builds reports.
- `src/cli.py` - command-line interface.

## Testing methods

Unit tests live in the `tests/` directory and use `unittest`.

## Command-line usage

```
python -m src test                 # run all unit tests
python -m src test -v              # verbose test output
python -m src score --employee-id E1001 --name "Alice" --output reports/alice.json
python -m src demo                 # run every processing function on sample data
python -m src info                 # show platform information
```

The `score` command exits with code 0 only when every test passes, which makes it suitable for CI/CD pipelines.

## FAQ

- **No tests discovered?** Make sure test files are named `test*.py` and placed in `tests/`.
- **Import errors?** Run commands from the project root so that the `src` package can be found.
- **How is the total score computed?** Each test module receives `pass rate x 100`; the total score is the mean of module scores.
