# Localized Data Processing and Automated Testing Platform

A standard-library-only Python 3.10 toolkit for common data processing operations,
with automated unit tests and local score feedback. No graphical interface is
required; everything runs from the command line.

## 1. Environment Setup

- Python 3.10 or newer (no third-party packages needed).
- Recommended layout:

```
project_root/
├── src/        # source code (this directory)
├── tests/      # unit tests, one file per module: test_<module>.py
└── reports/    # archived JSON score reports (created automatically)
```

Run all commands from the project root directory.

## 2. Module Description

Module `src/utils.py` provides:

| Function | Description | Returns |
|---|---|---|
| `compare_numbers(a, b)` | Numeric comparison for sorting/threshold checks | `-1`, `0` or `1` |
| `filter_data(data, condition)` | Keep items where `condition(item)` is true | `list` |
| `create_adder(n)` | Build an addition function `x -> x + n` | `callable(x)` |
| `extract_unique(data)` | Deduplicate while preserving first-occurrence order | `list` |
| `recursive_replace(data, target, replacement)` | Replace `target` in nested lists/tuples/dict values | same kind as input |
| `batch_map_replace(data, mapping)` | Map many values at once via a dict (`old -> new`) | same kind as input |

Notes:
- `compare_numbers` accepts real numbers (int, float, Fraction, Decimal); booleans, non-numbers and NaN raise errors.
- Dict keys are never modified by `recursive_replace` or `batch_map_replace`; only values are processed.
- `batch_map_replace` applies the mapping in a single pass, so replaced values are not mapped again.

## 3. Testing Methods

Unit tests live in `tests/` and should cover normal, abnormal and boundary cases.
Run them with the standard library:

```
python -m unittest discover -s tests -p "test*.py"
```

## 4. Command-Line Usage

```
python -m src.main                                   # demo + tests + score report (all)
python -m src.main --demo                            # show examples of every function
python -m src.main --test                            # run unit tests only
python -m src.main --score --user-id E001 --name "Alice"   # scores + archive with identity
```

Options:

- `--user-id`: employee ID or other identifier, printed and stored in the archive.
- `--name`: user name, printed and stored in the archive.
- `--demo`: run demonstration output.
- `--test`: run unit tests and print a summary.
- `--score`: run unit tests, print the detailed per-module score table and archive it.
- `--tests-dir`: custom test directory (default `tests/`).
- `--output-dir`: custom report directory (default `reports/`).

The exit code is `0` when all tests pass and `1` otherwise, so the command can be
used directly in CI/CD pipelines.

## 5. Scoring

Each test module (`test_<name>.py`) is one functional module. Modules share 100
points equally; a module's score is `100 / number_of_modules × pass_rate`.
Skipped tests count as not passed. The total score is printed and saved as JSON
in `reports/` together with the user identity and timestamp.

## 6. FAQ

**Q: `ModuleNotFoundError` when running the tests?**
Run commands from the project root. The entry point adds the root and `src/`
directories to `sys.path` automatically.

**Q: Why does `compare_numbers` raise `TypeError` for strings?**
The comparator is designed for numeric business logic; convert values to numbers first.

**Q: Why is `1` treated as equal to `True` in replacements?**
Replacement uses Python equality (`==`), so `1 == True`. Convert values beforehand if the distinction matters.

**Q: Where are reports stored?**
In `reports/` by default; change with `--output-dir`.

**Q: Score is 0 for a module with no tests?**
Modules are discovered from test files; a module without any test cases is not scored.
