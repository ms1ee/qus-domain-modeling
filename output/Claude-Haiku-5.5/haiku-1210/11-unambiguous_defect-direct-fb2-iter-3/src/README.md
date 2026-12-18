# Data Processing and Automated Testing Platform

A standard-library-only Python 3.10 platform for common data processing
operations, with automated unit tests and local scoring. Everything runs
from the command line.

## Environment Setup

- Python 3.10 or newer (no third-party packages required).
- Run all commands from the project root directory.

## Module Description

The `utils` package (`src/utils/`) provides:

| Function | Purpose |
|---|---|
| `compare_numbers(a, b)` | Returns -1, 0 or 1 for real numbers. |
| `filter_data(data, condition)` | Keeps items for which `condition(item)` is truthy. |
| `create_adder(n)` | Returns a function `x -> x + n`. |
| `extract_unique(data)` | Removes duplicates, keeping first-occurrence order. |
| `recursive_replace(data, target, replacement)` | Replaces matching values in nested lists, tuples and dict values. |
| `batch_map_replace(data, mapping)` | Replaces values using a `{old: new}` dict in a single pass. |

Other files:

- `src/main.py` - command-line entry point.
- `src/scoring.py` - runs per-module tests from `tests/` and computes scores.

## Testing Methods

Unit tests live in the `tests/` directory, one file per module
(`test_numeric.py`, `test_collections_ops.py`, `test_replacement.py`).

## Command-Line Usage

```
python src/main.py                    # demo + tests + score (default)
python src/main.py --demo             # function demo only
python src/main.py --test             # unit tests only (exit code 1 on failure)
python src/main.py --score            # score report only
python src/main.py --score --id 1001 --name "Alice" --report out/score.json
```

Options:

- `--id`: employee ID or user identifier.
- `--name`: participant name.
- `--report PATH`: write the score report as JSON.

## FAQ

**Why does a module score 0?**
Its test file is missing from `tests/` or failed to load. The report
includes a note explaining the reason.

**How is the total score computed?**
Each module's score is its passed-test percentage. The total is the
average of the module scores.

**Does the platform need network access?**
No. It uses only the Python standard library.
