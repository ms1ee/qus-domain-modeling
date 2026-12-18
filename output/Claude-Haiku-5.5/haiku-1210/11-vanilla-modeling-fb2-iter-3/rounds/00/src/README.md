# Localized Data Processing and Automated Testing Platform

A standard-library-only Python 3.10 platform for implementing and verifying common
data processing operations in a local environment. It has no graphical interface;
everything is driven from the command line so it can be wired into CI/CD or data
pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer (no third-party packages required).
- Run all commands from the project root (the directory containing `src/` and `tests/`).

```bash
python --version   # should print Python 3.10.x or newer
```

## 2. Project Layout

```
src/
  __init__.py     package marker and version
  __main__.py     allows `python -m src`
  utils.py        data processing functions
  scoring.py      local scoring script (pass rates, module scores, total score)
  main.py         command-line entry point
  README.md       this document
tests/            unit tests (managed separately, one file per area)
```

## 3. Module Description

| Module | Function | Description |
|---|---|---|
| Numeric Comparator | `compare_numbers(a, b)` | Returns -1 / 0 / 1 for a < b / a == b / a > b. |
| Conditional Filter | `filter_data(data, condition)` | Keeps items for which `condition(item)` is truthy. |
| Dynamic Adder Generator | `create_adder(n)` | Returns a function `f(x)` that returns `x + n`. |
| Unique List Extractor | `extract_unique(data)` | Keeps the first occurrence of each element, preserving order. |
| Recursive Replacer | `recursive_replace(data, target, replacement)` | Replaces `target` inside nested lists, tuples and dict values. |
| Batch Mapper & Replacer | `batch_map_replace(data, mapping)` | Replaces many elements at once using an old -> new mapping. |

Notes on behaviour:

- `compare_numbers` accepts real numbers only; booleans and NaN are rejected.
- `recursive_replace` and `batch_map_replace` return the same kind they receive
  (list, dict, tuple, or single value). Dict keys are never changed; only values.
- `batch_map_replace` is single-pass, so chained mappings are not followed.

## 4. Testing Methods

Unit tests live in the `tests/` directory and cover normal, abnormal and boundary
scenarios for each module.

```bash
python -m src.main test
```

Or directly with the standard library:

```bash
python -m unittest discover -s tests -t tests -p "test*.py" -v
```

## 5. Local Scoring

The scoring script runs the test suite, groups results by processing function and
computes:

- a pass rate and a score (0-100) for each module,
- a total score (the average of the six module scores),
- an overall pass rate.

## 6. Command-Line Usage

```bash
python -m src.main [--employee-id ID] [--name NAME] [--output PATH] COMMAND
```

| Command | Purpose |
|---|---|
| `info` | Show platform information and available functions. |
| `run` | Execute every processing function with sample data. |
| `test` | Run all unit tests. |
| `score` | Run tests and print the score report. |
| `all` | Run `info`, `run`, `test` and `score` (default when no command is given). |

Examples:

```bash
# One-click execution of everything
python -m src.main

# Submit with identity and archive the report as JSON
python -m src.main --employee-id E1001 --name "Alice" --output reports/E1001.json score

# Use in CI: the exit code is 0 only when all tests pass
python -m src.main test
```

The `--employee-id`, `--name` and `--output` options must be placed before the
command name. The archived JSON contains the submission ID, identity, total score,
pass rate, generation time (UTC) and per-module details.

`python -m src` is equivalent to `python -m src.main`.

## 7. FAQ

**Q: The command says the tests directory was not found.**
Run the command from the project root, and make sure a `tests/` directory exists
next to `src/`.

**Q: Why is a module scored 0?**
A module scores 0 when no test case name refers to its function, or when all of its
tests fail, error, or are skipped.

**Q: Why does `compare_numbers(True, 1)` raise `TypeError`?**
Booleans are intentionally rejected to avoid silent mistakes in numeric logic.

**Q: Does `recursive_replace` replace a whole list equal to the target?**
No. Containers are traversed, and only non-container values are compared with the
target.

**Q: Which Python version is required?**
Python 3.10 or newer. Only the standard library is used.

**Q: Can I write the report to a custom location?**
Yes, use `--output PATH`. Parent directories are created automatically.
