# Localized Data Processing and Automated Testing Platform

A standard-library-only Python 3.10 platform for common data processing
operations, automated unit testing, and local score feedback. It is driven
entirely from the command line, so it can be used in CI/CD or data pipeline
scripts.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

Run every command from the project root (the directory containing `src/` and `tests/`).

## 2. Module Description

| Module | Purpose |
|---|---|
| `src/utils.py` | Data processing functions (see below). |
| `src/scoring.py` | Runs the unit tests in `tests/`, computes module pass rates and total score, and renders reports. |
| `src/cli.py` | Command-line interface. |
| `src/__main__.py` | Entry point enabling `python -m src`. |

### Functions in `src/utils.py`

- `compare_numbers(a, b)` returns `-1`, `0`, or `1`. Raises `TypeError` for non-numeric input and `ValueError` for NaN.
- `filter_data(data, condition)` returns a new list containing the items for which `condition(item)` is true, in original order. The PRD description is ambiguous about whether matching items are kept or dropped; this implementation keeps them. To drop matching items, pass a negated condition, e.g. `lambda x: not is_bad(x)`.
- `create_adder(n)` returns a function `adder(x)` that returns `x + n`.
- `extract_unique(data)` returns the elements that occur exactly once, preserving order. Unhashable elements are supported.
- `recursive_replace(data, target, replacement)` replaces `target` at any nesting depth. Lists and tuples are processed element by element; dict values are processed (keys are not). Returns the same kind as the input.
- `batch_map_replace(data, mapping)` applies an `old -> new` mapping to every element at any nesting depth. Dict values are processed (keys are not). Returns the same kind as the input.

## 3. Testing Methods

Unit tests live in the `tests/` directory and are named `test_<module>.py`.
Each test module is treated as a scored module by the scoring script.

Run all tests:

```
python -m src test
```

Run the tests directly with unittest:

```
python -m unittest discover -s tests -t tests
```

## 4. Command-Line Usage

```
python -m src demo  [--employee-id ID] [--name NAME]
python -m src test  [--employee-id ID] [--name NAME]
python -m src score [--employee-id ID] [--name NAME] [--format text|json] [--output PATH]
python -m src all   [--employee-id ID] [--name NAME] [--format text|json] [--output PATH]
```

- `demo` executes every function with sample data.
- `test` runs all unit tests. Exit code is `0` on success, `1` on failure.
- `score` runs the tests and prints a score report.
- `all` runs the tests and then the score report. Exit code is `0` only when all tests pass.
- `--employee-id` and `--name` identify the submitter and are included in the report.
- `--format` selects `text` (default) or `json`.
- `--output` writes the report to a file as well as printing it.

### Scoring

Each test module receives an equal share of 100 points, multiplied by its pass rate
(passed tests / total tests). The total score is the sum of the module scores.

## 5. FAQs

**Q: Why does `python src/cli.py` fail?**
Run the platform as a module from the project root: `python -m src ...`. This keeps the `src` package importable.

**Q: The score is 0 even though the code is correct.**
Check that the test files are named `test_*.py` and located in `tests/`. If the directory is missing, the score is 0.

**Q: Does `filter_data` keep or drop matching items?**
It keeps items for which the condition is true. Use a negated condition to drop them.

**Q: Can I use the platform without a terminal?**
Yes. Import `src.utils` or `src.scoring` from any Python 3.10+ script.
