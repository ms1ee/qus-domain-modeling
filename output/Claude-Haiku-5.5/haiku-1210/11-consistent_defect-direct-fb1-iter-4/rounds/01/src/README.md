# Data Processing & Automated Testing Platform

A localized, standard-library-only Python 3.10 platform for common data
processing operations, with automated tests and local score feedback.

## Environment Setup

- Python 3.10 or newer. No third-party packages are required.
- Run all commands from the project root directory.

## Module Description

`src/utils.py` provides:

- `compare_numbers(a, b)` – returns -1, 0 or 1.
- `filter_data(data, condition)` – keeps items for which `condition(item)` is true.
- `create_adder(n)` – returns a function `x -> x + n`.
- `extract_unique(data)` – returns elements occurring exactly once, in original order.
- `recursive_replace(data, target, replacement)` – replaces matching elements in nested
  lists, tuples and dict values (dict keys are untouched); returns the same kind.
- `batch_map_replace(data, mapping)` – applies an `old -> new` mapping to elements
  (recursively, single pass, no chaining); returns the same kind.

`src/scoring.py` runs the unit tests in `tests/`, computes per-module pass rates
and a total score (0–100), and prints a report.

`src/main.py` is the command-line entry point.

## Testing Methods

Run all tests and the score report:

```
python -m src.scoring
```

## Command-Line Usage

```
python -m src.main --id E1001 --name Alice                 # demo + tests + score
python -m src.main --mode demo                             # demo only
python -m src.main --mode test --output-json reports/s.json  # tests and JSON report
```

Options:

- `--id` – employee ID or other user identifier.
- `--name` – user name, included in the report.
- `--mode` – `all` (default), `demo`, or `test`.
- `--output-json` – save the score report as JSON.

The exit code is `0` when the total score is 100, otherwise `1`.

## FAQ

**Q: Why does the score show failures when the tests look fine?**
A: Skipped tests count as not passed. Import errors in test modules are counted as failures.

**Q: Does `filter_data` remove or keep matching items?**
A: It keeps items for which the condition is true. To drop matching items, negate the condition.

**Q: Are dict keys processed by the replacers?**
A: No. Only dict values are processed.
