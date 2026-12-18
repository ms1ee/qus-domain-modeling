# Localized Data Processing and Automated Testing Platform

## Environment setup

- Python 3.10 or newer (standard library only, no third-party packages).
- Run every command from the project root directory.

## Module description

- `src/utils.py` – data processing functions:
  - `compare_numbers(a, b)` returns -1, 0 or 1.
  - `filter_data(data, condition)` keeps items where the condition is truthy.
  - `create_adder(n)` returns a function that adds `n`.
  - `extract_unique(data)` keeps the first occurrence of each element.
  - `recursive_replace(data, target, replacement)` replaces elements in nested data.
  - `batch_map_replace(data, mapping)` replaces elements using an `old -> new` mapping.
- `src/scoring.py` – local scoring script: runs the unit tests in `tests/`, computes
  pass rates per module and produces scores (maximum 100 points, equal weight per module).
- `src/cli.py` – command-line interface.

## Testing methods

Unit tests live in `tests/` (one file per module, e.g. `tests/test_utils.py`).
Run them with the scoring command below, or directly:

    python -m unittest discover -s tests -t tests

## Command-line usage

Run all tests and produce the score report (default command):

    python -m src

Identify the submitter and archive the report as JSON:

    python -m src --employee-id E1001 --name "Alice" score --output reports/alice.json

Data processing operations:

    python -m src process compare 3 5
    python -m src process filter --data "[1,5,9]" --op gt --value 4
    python -m src process add --n 10 --data "[1,2]"
    python -m src process unique --data "[1,1,2,3,2]"
    python -m src process replace --data '{"a":[1,"x"]}' --target '"x"' --replacement '"y"'
    python -m src process map --data '["a","b"]' --mapping '{"a":"A"}'

The exit code is 0 when all unit tests pass, 1 when some fail and 2 on invalid input.

## FAQ

- **Why does scoring report a failure?** At least one unit test failed; the
  summary lists failed test IDs.
- **Where is the archived report?** At the path given to `--output`, as JSON.
- **Can I use it in CI/CD?** Yes: rely on the exit code of `python -m src`.
