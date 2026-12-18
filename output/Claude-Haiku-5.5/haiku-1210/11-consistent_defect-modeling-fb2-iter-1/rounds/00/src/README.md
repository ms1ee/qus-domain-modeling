# Localized Data Processing & Automated Testing Platform

A standard-library-only (Python 3.10) platform for common data processing operations,
with automated unit tests and local score feedback. No GUI is required; everything runs
from the command line, so it can be integrated into CI/CD or data pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer. No third-party packages are needed.
- Run all commands from the project root (the directory that contains `src/` and `tests/`).

## 2. Module Description

`src/utils.py` provides the data processing functions:

| Function | Description |
|---|---|
| `compare_numbers(a, b)` | Returns `-1`, `0` or `1`. Raises `TypeError` for non-numeric input and `ValueError` for NaN. |
| `filter_data(data, condition)` | Returns a new list of items for which `condition(item)` is truthy. |
| `create_adder(n)` | Returns a function `add(x)` that returns `x + n`. |
| `extract_unique(data)` | Returns elements occurring exactly once, keeping the original order. |
| `recursive_replace(data, target, replacement)` | Replaces `target` at any depth in lists, tuples and dict values. Returns the same kind of structure. |
| `batch_map_replace(data, mapping)` | Replaces many elements in one pass using a dict or an iterable of `(old, new)` pairs. Returns the same kind of structure. |

Supporting modules:

- `src/scoring.py` runs the unit tests in `tests/`, computes per-module pass rates and scores
  (score = pass rate x 100), and computes the total score as the equal-weight average of module scores.
- `src/cli.py` implements the command-line interface.

## 3. Testing Methods

Unit tests live in the `tests/` directory and use the standard `unittest` framework. They
cover normal, abnormal and boundary scenarios. Run them with:

```
python -m unittest discover -s tests -t tests
```

## 4. Command-Line Usage

```
python -m src                                   # demo + tests + score report (default "all")
python -m src all --employee-id E001 --name "Alice"
python -m src test                              # unit tests only; exit code 1 on failure
python -m src score --format json --output reports/score.json
python -m src demo                              # run functions on sample data
python -m src functions                         # list available functions
```

Common options (accepted by every command):

- `--employee-id ID` and `--name NAME`: identity marking for archiving the result.
- `--format {text,json}`: score report format (default `text`).
- `--output PATH`: also write the score report to a file.
- `--tests-dir DIR`: directory containing unit tests (default `tests/`).

Exit codes: `0` on success, `1` when any unit test fails (for `all` and `test`), `2` on
I/O or argument errors while writing the report.

## 5. FAQ

**Q: Why does `filter_data` keep items for which the condition is True?**
A: `filter_data` retains the items that satisfy the condition. To drop matching items
(for example, noisy log lines), pass a condition that returns `False` for those items,
e.g. `filter_data(logs, lambda line: "DEBUG" not in line)`.

**Q: Does `recursive_replace` change the input?**
A: No. It builds and returns new lists, tuples and dicts. Dict keys are never replaced.

**Q: Why is my module score 0?**
A: The module has no discovered tests, or its tests failed. Test modules are named
`test_<module>.py` so that they map to a module such as `utils`.

**Q: Can I run the scoring script in CI?**
A: Yes. Use `python -m src score --format json --output reports/score.json` and check the exit code,
or parse `totalScore` from the JSON output.
