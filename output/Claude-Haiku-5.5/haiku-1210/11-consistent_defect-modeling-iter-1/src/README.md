# Data Processing & Automated Testing Platform

A local, standard-library-only Python 3.10 platform for common data processing
operations, automated unit testing, and local score feedback. Everything runs
from the command line, so it can be plugged into CI/CD or data pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer (no third-party packages required).
- Clone or copy the project so that the layout is:

```
project-root/
├── src/        # platform source code (this directory)
├── tests/      # unit tests, one file per functional module
└── reports/    # archived score reports (created automatically)
```

Run all commands from the project root.

## 2. Module Description

All functions live in `src/utils.py`:

| Function | Purpose |
|---|---|
| `compare_numbers(a, b)` | Returns `-1`, `0` or `1` for numeric comparison. Raises `TypeError` for non-numbers and `ValueError` for NaN. |
| `filter_data(data, condition)` | Returns a new list of items for which `condition(item)` is truthy. To drop matching items (e.g. log cleaning), pass a negated condition. |
| `create_adder(n)` | Returns a function `x -> x + n`. |
| `extract_unique(data)` | Returns elements occurring exactly once, keeping original order. Supports unhashable elements. |
| `recursive_replace(data, target, replacement)` | Replaces `target` in nested lists, tuples and dict values. Dict keys are unchanged. Returns the same kind of structure. |
| `batch_map_replace(data, mapping)` | Maps many values at once using a dict (or `(old, new)` pairs). Single pass; works on lists, dict values and single values. |

Other files:

- `src/scoring.py` – runs each module's tests, computes pass rates and scores, and archives JSON reports.
- `src/cli.py` – command-line interface.
- `src/__main__.py` – enables `python -m src`.
- `src/__init__.py` – platform metadata (name, version, environment).

## 3. Testing Methods

Unit tests live in `tests/` (one file per module, for example
`tests/test_compare_numbers.py`, `tests/test_filter_data.py`, ...). Each file
should cover normal, abnormal and boundary cases.

Run the whole suite:

```
python -m src test
```

or directly with unittest:

```
python -m unittest discover -s tests -p "test_*.py"
```

## 4. Command-Line Usage

```
python -m src demo                                   # run every function on sample data
python -m src test                                   # run the full unit test suite
python -m src score --employee-id E001 --name "Alice" # run tests, print and archive score
python -m src score --employee-id E001 --output-dir my_reports
python -m src all --employee-id E001 --name "Alice"  # demo + tests + scoring
python -m src --version
```

Score reports are written as JSON to `reports/` (or `--output-dir`). Each report
contains the report ID, generation time, module-level pass rates and scores,
the total score, and the user identity and submission parameters.

Scoring rules: each of the six functional modules contributes equally to the
total score (0–100). A module's score is `passed tests / total tests × 100`.
A module with a missing test file scores 0.

Exit codes: `0` on success; `1` if any test fails (for `test` and `all`).

## 5. FAQ

**Q: `ModuleNotFoundError: No module named 'src'`**
Run commands from the project root, using `python -m src ...`.

**Q: How do I drop items instead of keeping them with `filter_data`?**
Negate the condition: `filter_data(data, lambda x: not is_noise(x))`.

**Q: Why does `compare_numbers` reject booleans?**
`bool` is a subclass of `int` in Python; rejecting it avoids silent mistakes.

**Q: Where are the reports stored?**
In `reports/` by default. Use `--output-dir` to change the location.

**Q: My module shows score 0 with "test file missing".**
Create `tests/test_<function_name>.py` for that module.
