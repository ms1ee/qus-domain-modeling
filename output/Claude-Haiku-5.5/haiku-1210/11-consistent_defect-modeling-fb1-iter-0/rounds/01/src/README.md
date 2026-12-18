# Data Processing & Automated Testing Platform

A standard-library-only Python 3.10 platform for common data processing
operations, automated unit tests, and local score feedback.

## Environment Setup

- Python 3.10 or newer. No third-party packages are required.
- Run every command from the project root directory.

## Modules

`src/utils.py` provides:

| Function | Purpose |
|---|---|
| `compare_numbers(a, b)` | Returns -1, 0 or 1 for two numbers. |
| `filter_data(data, condition)` | Keeps items for which `condition(item)` is true. |
| `create_adder(n)` | Returns a function `x -> x + n`. |
| `extract_unique(data)` | Returns elements occurring exactly once, in original order. |
| `recursive_replace(data, target, replacement)` | Replaces `target` in nested lists, tuples and dict values. |
| `batch_map_replace(data, mapping)` | Replaces elements using a dict of old -> new values in one pass. |

## Command-Line Usage

```
python -m src                    # demo + tests + score (default)
python -m src demo               # example calls of all functions
python -m src test               # unit tests only
python -m src score              # tests and score report
python -m src --employee-id E001 --name "Alice" score --report out/score.json
```

The `--employee-id` and `--name` options identify the submitter; with
`--report` the execution run and score report are archived as JSON.
The default command exits with status 1 if any test fails.

## Testing Methods

Unit tests live in the `tests/` directory and are discovered with `unittest`.
Test classes are mapped to modules for scoring:

| Module | Test class |
|---|---|
| Numeric Comparator | `TestCompareNumbers` |
| Conditional Filter | `TestFilterData` |
| Dynamic Adder Generator | `TestCreateAdder` |
| Unique List Extractor | `TestExtractUnique` |
| Recursive Replacer | `TestRecursiveReplace` |
| Batch Mapper & Replacer | `TestBatchMapReplace` |

Each module is worth an equal share of 100 points. A module's score is its
pass rate multiplied by its share.

## FAQ

- **Why does `python src/cli.py` fail?** Run the platform as a module:
  `python -m src`.
- **Why is `compare_numbers(True, 1)` an error?** Booleans are rejected to
  avoid silent mistakes; only int and float are accepted.
- **Does `batch_map_replace` chain replacements?** No. Each element is
  replaced at most once per call.
