# Data Processing and Automated Testing Platform

A local, standard-library-only Python 3.10 platform for common data processing
operations, automated unit testing, and local score feedback. It is driven
entirely from the command line, so it can be used in CI/CD or data pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

Run all commands from the project root (the directory that contains `src/` and `tests/`).

## 2. Project Layout

```
project_root/
├── src/
│   ├── __init__.py
│   ├── __main__.py     # entry point for `python -m src`
│   ├── cli.py          # command-line interface
│   ├── scoring.py      # test discovery, pass rates, report archiving
│   ├── utils.py        # data processing functions
│   └── README.md
├── tests/              # unit tests (test_*.py), managed by the team
└── reports/            # archived score reports (created automatically)
```

## 3. Module Description

`src/utils.py` provides the following functions:

| Function | Description |
|---|---|
| `compare_numbers(a, b)` | Returns `-1`, `0` or `1`. Raises `TypeError` for non-numbers (booleans are rejected) and `ValueError` for NaN. |
| `filter_data(data, condition)` | Returns a new list with the items for which `condition(item)` is true. |
| `create_adder(n)` | Returns a function `add(x)` that returns `x + n`. |
| `extract_unique(data)` | Returns the first occurrence of each element, preserving order. Works with unhashable elements too. |
| `recursive_replace(data, target, replacement)` | Replaces every element equal to `target` inside lists, tuples and dict values, recursively. Returns the same kind of structure. |
| `batch_map_replace(data, mapping)` | Applies many `old -> new` replacements in a single pass. `mapping` is a dict or a list of `(old, new)` pairs. Returns the same kind of structure. |

`src/scoring.py` runs the tests in `tests/`, treats each `test_*.py` file as a
functional module, and computes per-module pass rates and a total score.

## 4. Running Tests

Run everything with the CLI (see section 5), or use the standard library directly:

```
python -m unittest discover -s tests -p "test_*.py" -t tests
```

## 5. Command-Line Usage

```
python -m src [--user-id ID] [--name NAME] [COMMAND] [options]
```

| Command | Purpose |
|---|---|
| `all` (default) | Runs the demo, the tests and the score in one go. |
| `demo` | Prints examples of every utility function. |
| `test` | Runs all unit tests with verbose output. |
| `score` | Runs the tests and prints per-module and total scores. |

Options for `score` and `all`:

- `--output PATH`, `-o PATH`: write the JSON report to a specific file.
- `--no-archive`: do not archive the report to `reports/`.

Examples:

```
python -m src
python -m src --user-id E1001 --name Alice score
python -m src --user-id E1001 --name Alice score -o reports/alice.json
python -m src test
```

Exit codes: `0` on success (all tests passed), `1` when any test fails or
there are no tests, and `2` when the `tests/` directory is missing.
Identity values are written into the terminal banner and the JSON report.

## 6. Score Reports

Each report contains:

- `identity`: the `user_id` and `name` supplied on the command line.
- `modules`: for each functional module, the total, passed and failed test counts, the pass rate, and the failed test IDs.
- `summary`: overall totals and `total_score` (the percentage of passed tests).

By default reports are saved to `reports/score_<user_id>_<name>_<timestamp>.json`.

## 7. FAQ

**Q: The tests cannot import `utils`.**
A: The scoring runner adds `src/` and the project root to `sys.path`. If you run tests another way, use `python -m unittest` from the project root or add `src/` to `PYTHONPATH`.

**Q: `python -m src` reports "tests directory not found".**
A: Run the command from the project root, or make sure `tests/` exists next to `src/`.

**Q: Why does `compare_numbers(True, 1)` raise an error?**
A: Booleans are not accepted as numbers, to avoid silent logic mistakes.

**Q: Why are skipped tests counted as not passed?**
A: Only tests that actually pass earn score, so skipped tests do not inflate the pass rate.

**Q: Can I use my own identifiers?**
A: Yes. Any string works for `--user-id` and `--name`. Characters other than letters, digits, `_` and `-` are replaced with `_` in archived file names.
