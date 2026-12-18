# LocalDataPlatform 1.0.0

A localized data processing and automated testing platform. It is written in
Python 3.10 using only the standard library and runs entirely from the command line,
so it can be integrated into CI/CD or data pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer (no third-party packages required).
- Run every command from the project root directory (the directory that contains `src/` and `tests/`).

```bash
python --version   # should print Python 3.10.x or newer
```

## 2. Module Description

| Module | Path | Purpose |
|---|---|---|
| Data processing utilities | `src/utils.py` | Numeric comparison, filtering, adder generation, unique extraction, recursive replacement, batch mapping |
| Models | `src/models.py` | Lightweight data classes for users, submissions, scores and reports |
| Scoring script | `src/scoring.py` | Runs unit tests, computes per-module pass rates and scores, writes reports |
| CLI | `src/cli.py` | Command-line entry point with subcommands |

### Functions in `src/utils.py`

- `compare_numbers(a, b)` returns `-1`, `0` or `1`. Raises `TypeError` for non-numbers and `ValueError` for NaN.
- `filter_data(data, condition)` returns a new list of items for which `condition` is truthy.
- `create_adder(n)` returns a function `adder(x)` that returns `x + n`.
- `extract_unique(data)` returns unique elements in first-occurrence order (works with unhashable items).
- `recursive_replace(data, target, replacement)` replaces matching elements in nested lists, tuples and dict values. The same container kind is returned.
- `batch_map_replace(data, mapping)` replaces elements according to a dict of `old -> new`, recursively through lists, tuples and dict values.

## 3. Testing Methods

Unit tests live in the `tests/` directory and are named `test_*.py`. Each functional
module should have tests covering normal, abnormal and boundary scenarios.

Run all tests:

```bash
python -m src test
python -m src test -v        # verbose output
```

## 4. Command-Line Usage

```bash
python -m src --help
python -m src --version
python -m src demo                                   # run every function with sample data
python -m src test                                   # run all unit tests
python -m src score --employee-id E1001 --name Alice # run tests and produce a score report
python -m src score --employee-id E1001 --output reports/alice.json
python -m src all --employee-id E1001 --name Alice   # demo + tests + scoring
```

The exit code is `0` when everything succeeds and `1` when a test fails.

### Scoring

The scoring script runs every test, groups results by functional module
(`compare_numbers`, `filter_data`, `create_adder`, `extract_unique`,
`recursive_replace`, `batch_map_replace`) using the test method name prefix
(e.g. `test_filter_data_*`), and computes:

- `passRate = passed / total` for each module;
- `score = passRate * 100` for each module (two decimals);
- `totalScore` = average of the module scores.

Reports are printed to the console and archived as JSON in `reports/` by default
(or at the path given by `--output`). Each report contains the employee ID and name
when they are supplied, plus a submission ID and report ID.

You can also run the scoring script directly:

```bash
python -m src.scoring --employee-id E1001 --name Alice
```

## 5. FAQ

**Q: `ModuleNotFoundError: No module named 'src'`**
A: Run commands from the project root, not from inside `src/`.

**Q: The score is 0 even though my code works.**
A: Make sure your test files are in `tests/` and named `test_*.py`, and that test
method names start with the function name they verify (for example `test_extract_unique_...`).

**Q: Can I use the platform without a terminal?**
A: Yes. Call `src.cli.main([...])` from any Python script, or add `python -m src all`
to your CI pipeline and check the exit code.

**Q: Where are the reports stored?**
A: In `reports/` under the project root unless `--output` is given.

**Q: Why does `compare_numbers` reject `True`/`False`?**
A: Booleans are a subclass of `int` in Python; the platform rejects them to avoid silent mistakes.
