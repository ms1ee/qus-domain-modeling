# Data Processing & Self-Check Platform

A standard-library-only Python 3.10 platform for common data processing
operations, with a built-in local scoring tool for quality self-checks.

## Environment Setup

- Python 3.10 or newer
- No third-party dependencies

## Module Description

`src/utils` (package) provides:

| Function | Description |
|----------|-------------|
| `compare_numbers(a, b)` | Returns -1, 0 or 1. Raises `TypeError` for non-numeric input, `ValueError` for NaN. |
| `filter_data(data, condition)` | Returns a new list of items satisfying `condition`. |
| `create_adder(n)` | Returns a function `x -> x + n`. |
| `extract_unique(data)` | Returns unique items in first-occurrence order (supports unhashable items). |
| `recursive_replace(data, target, replacement)` | Replaces matching elements in nested lists, tuples and dict values. Returns the same kind as input. |
| `batch_map_replace(data, mapping)` | Replaces many elements at once using a dict (or iterable of pairs). Single pass, no chaining. |

`src/scoring.py` runs built-in checks for every module and computes pass
rates and a total score (0-100, each module weighted equally).

`src/cli.py` is the command-line entry point.

## Command-Line Usage

Run from the project root:

```
python src/cli.py --id E1001 --name "Alice"
python src/cli.py --id E1001 --name "Alice" --output reports/alice.json
python src/cli.py --demo
```

Or as a module:

```
python -m src.cli --id E1001 --name "Alice"
```

Options:

- `--id`: employee ID for identity marking (default `unknown`)
- `--name`: participant name (default `unknown`)
- `--output`: archive the report as JSON at the given path
- `--demo`: print usage examples before scoring

The exit code is `0` when the total score is 100, and `1` otherwise, which
makes the tool usable in CI/CD pipelines.

## FAQ

**Why does `recursive_replace` not replace `True` when the target is `1`?**
Booleans are treated as distinct from numbers to avoid accidental matches.

**Is the input data modified?**
No. All functions return new objects.

**Does `batch_map_replace` apply mappings repeatedly?**
No. Each element is replaced at most once per call.
