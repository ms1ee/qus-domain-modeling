# Localized Data Processing & Automated Testing Platform

A standard-library-only Python 3.10 toolkit for common data processing
operations, with automated tests and local scoring. No GUI; everything is
driven from the command line.

## 1. Environment Setup

- Python 3.10 or newer (no third-party packages required).
- Run all commands from the project root (the directory containing `src/` and `tests/`).

## 2. Module Description

Module `src/utils.py` exposes:

| Function | Description |
|---|---|
| `compare_numbers(a, b)` | Returns -1, 0 or 1. Accepts int/float (bool rejected); NaN raises `ValueError`. |
| `filter_data(data, condition)` | Returns a list of items for which `condition(item)` is true. |
| `create_adder(n)` | Returns a function `f(x) = x + n`. |
| `extract_unique(data)` | Returns unique elements in first-occurrence order; works with unhashable items. |
| `recursive_replace(data, target, replacement)` | Replaces `target` in nested lists, tuples and dict values (keys kept). Returns the same kind as input. |
| `batch_map_replace(data, mapping)` | Applies a `{old: new}` mapping to every element in one pass, recursively. Returns the same kind as input. |

Element matching in the replacement functions is type-strict (`True` does not
match `1`, and `1` does not match `1.0`).

`src/scoring.py` runs all tests in `tests/`, groups them by module, and prints
per-module pass rates, module scores and a total score (0-100). Optionally it
writes a JSON report.

`src/main.py` is the command-line entry point.

## 3. Testing Methods

Run the full suite with verbose output:

```
python -m src.main --mode test
```

Or run the scoring report (which also runs every test):

```
python -m src.main --mode score --user-id E1001 --name "Alice"
```

## 4. Command-Line Usage

```
python -m src.main [--user-id ID] [--name NAME] [--mode {demo,test,score,all}] [--report PATH]
```

- `--user-id` / `--name`: identity marking, shown in the output and in the report.
- `--mode`:
  - `demo`: prints examples of every function.
  - `test`: runs the unit tests verbosely.
  - `score`: runs tests and prints the score report.
  - `all` (default): demo followed by score.
- `--report PATH`: write the JSON score report to `PATH` (directories are created as needed).

The exit code is `0` when all tests pass and `1` otherwise, which makes the
command suitable for CI/CD pipelines. `python -m src` is equivalent to `python -m src.main`.

Example with archiving:

```
python -m src.main --mode score --user-id E1001 --name "Alice" --report reports/E1001.json
```

## 5. FAQ

**Q: Why does `python src/main.py` fail?**
Run the program as a module from the project root: `python -m src.main`.

**Q: Why is `True` not replaced when I target `1`?**
Matching is type-strict by design, to avoid the Python quirk where `True == 1`.

**Q: What does the score measure?**
Each test module counts as one functional module with score
`100 * passed / total`. The total score is the average of the module scores.

**Q: How do I add a new module?**
Add its implementation under `src/` and its tests as `tests/test_<name>.py`;
the scoring script discovers it automatically.
