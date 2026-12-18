# Localized Data Processing and Testing Platform

A standard-library-only Python 3.10 platform for common data processing
operations, automated unit testing and local score feedback. It is driven
entirely from the command line, so it can be used in CI/CD or data pipelines.

## Environment setup

- Python 3.10 or newer.
- No third-party packages are required.
- Run every command from the project root (the directory that contains `src/`).

## Modules

All processing functions live in `src/utils.py`:

| Function | Description |
|---|---|
| `compare_numbers(a, b)` | Returns -1, 0 or 1. Raises `TypeError` for non-numbers and `ValueError` for NaN. |
| `filter_data(data, condition)` | Returns a new list with the items for which `condition(item)` is true. |
| `create_adder(n)` | Returns a function `add(x)` that returns `x + n`. |
| `extract_unique(data)` | Returns the elements occurring exactly once, keeping their original order. |
| `recursive_replace(data, target, replacement)` | Replaces `target` at any depth in lists, tuples and dict values. Returns the same kind of object. |
| `batch_map_replace(data, mapping)` | Replaces each element found as a key of `mapping` with its value, at any depth. Returns the same kind of object. |

Supporting modules:

- `src/scoring.py` runs the unit tests, groups results by module and computes
  pass rates, module scores and the total score (0-100). Reports are written
  as JSON to `reports/`.
- `src/cli.py` implements the command-line interface.

Note on `filter_data`: the PRD describes both "retain matching items" and
"drop matching items" for log filtering. The implementation follows the
interface contract: matching items are retained. To drop matching items, pass
a negated condition, for example `lambda x: not is_noise(x)`.

## Testing

Unit tests are placed in the `tests/` directory at the project root and are
discovered automatically by `unittest` using the pattern `test*.py`.

```
python -m src test
```

## Command-line usage

```
python -m src demo                                   # demonstrate all functions
python -m src test                                   # run unit tests
python -m src score --employee-id E1001 --name "Alice"   # tests + score report
python -m src all --employee-id E1001 --name "Alice"     # demo + tests + score
python -m src score --output my_report.json          # choose the report path
```

Identity parameters (`--employee-id`, `--name`) are written into the JSON
report together with a unique submission ID and a timestamp.

Exit codes: `0` on success; `1` when a test fails, no tests are found, or the
arguments are invalid.

## Score report

The report contains `totalScore`, `modules` (each with `totalTests`,
`passedTests`, `passRate`, `score`), `failedTests`, and submission and user
information. A module score is its pass rate multiplied by 100. The total
score is the mean of the module scores.

## FAQ

**Q: The tests directory does not exist. What happens?**
The scoring script reports zero tests and a total score of 0. Create the
`tests/` directory with `test*.py` files to get a score.

**Q: Why is a test counted as failed when it was skipped?**
Skipped tests are not counted as passed, so they do not raise the score.

**Q: Can I run the platform from another directory?**
Run `python -m src` from the project root so that the `src` package is found.

**Q: Why does `compare_numbers` reject `True` and `False`?**
Booleans are a subclass of `int` in Python. They are rejected to avoid
accidental comparisons.
