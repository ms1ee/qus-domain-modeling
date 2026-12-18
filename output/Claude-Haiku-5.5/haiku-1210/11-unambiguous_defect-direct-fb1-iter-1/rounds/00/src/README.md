# Data Processing & Automated Testing Platform

A standard-library-only (Python 3.10+) toolkit of common data processing helpers, with
automated unit tests and a local scoring script. Everything is driven from the command line.

## Environment Setup

- Python 3.10 or newer. No third-party packages are required.
- Run all commands from the project root (the directory that contains `src/` and `tests/`).

## Project Layout

```
src/
  __init__.py          package marker
  main.py              one-click CLI: demo, tests, scoring, identity marking
  scoring.py           local scoring script (per-module pass rates and total score)
  utils/
    __init__.py        public API re-exports
    _common.py         shared helpers (number check, strict equality, mapping lookup)
    comparator.py      compare_numbers(a, b)
    filtering.py       filter_data(data, condition)
    adder.py           create_adder(n)
    unique.py          extract_unique(data)
    replacer.py        recursive_replace(data, target, replacement)
    mapper.py          batch_map_replace(data, mapping)
tests/                 unit tests (one file per module, e.g. tests/test_comparator.py)
reports/               archived score reports (created automatically)
```

## Module Description

| Function | Purpose |
|---|---|
| `compare_numbers(a, b)` | Returns `-1`, `0` or `1`. Accepts int/float (not bool); raises `TypeError` for other types and `ValueError` for NaN. |
| `filter_data(data, condition)` | Returns a new list containing items for which `condition(item)` is truthy. |
| `create_adder(n)` | Returns a function `adder(x)` that returns `x + n`. |
| `extract_unique(data)` | Returns unique elements preserving first-occurrence order. Works with unhashable items. |
| `recursive_replace(data, target, replacement)` | Replaces matching values in nested lists, tuples and dict values; returns the same container kind. |
| `batch_map_replace(data, mapping)` | Replaces each element (or dict value) found in `mapping`, without recursion. |

## Testing Methods

Run the full unit test suite:

```
python -m unittest discover -s tests -t tests -p "test_*.py" -v
```

Or use the platform entry point (see below).

## Command-Line Usage

```
python src/main.py [--name NAME] [--id EMPLOYEE_ID] [--mode {all,demo,test,score}]
```

- `--name` / `--id`: identity marking. Shown in the output and used to name the archived score report.
- `--mode all` (default): runs the demo, the unit tests, and the scoring script.
- `--mode demo`: prints example usage of every function.
- `--mode test`: runs the unit tests only.
- `--mode score`: runs the scoring script only.

Run scoring directly:

```
python src/scoring.py --name "Alice" --id "E1001"
```

The report is written to `reports/<id>_score.json`. Each of the six modules contributes an equal share of 100 points, multiplied by its pass rate.

Both scripts can be called from CI pipelines; `main.py` exits with status 1 when unit tests fail in `all` or `test` mode.

## FAQ

**Q: Why does `compare_numbers` reject strings?**
A: The function is designed for numeric business comparisons. Pass numbers, or convert the values first.

**Q: Is `True` treated as `1`?**
A: No. Booleans are rejected by the numeric checks. In recursive and mapping replacement, booleans are not confused with integers.

**Q: What happens when a module's test file is missing?**
A: The scoring script assigns 0 points for that module and records a note in the report.

**Q: Do the replacement functions modify the input?**
A: No. They return new containers and leave the original data unchanged.

**Q: Where are the reports stored?**
A: In the `reports/` directory at the project root. The directory is created on demand.
