# Data Processing & Automated Testing Platform

A local, standard-library-only Python 3.10 platform for common data
processing operations and automated verification of their correctness.
Everything runs from the command line, so it can be wired into CI/CD or
data pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer (no third-party packages required).
- Run all commands from the project root (the directory that contains `src/` and `tests/`).

```bash
python --version   # should print Python 3.10.x or newer
```

## 2. Module Description

All processing functions live in `src/utils.py`:

| Function | Purpose |
|----------|---------|
| `compare_numbers(a, b)` | Returns -1 / 0 / 1 for numeric comparison (sorting, thresholds). |
| `filter_data(data, condition)` | Returns a new list with the items for which `condition(item)` is true. |
| `create_adder(n)` | Returns a function `f(x) = x + n` for parameterized corrections. |
| `extract_unique(data)` | Returns elements occurring exactly once, keeping original order. |
| `recursive_replace(data, target, replacement)` | Replaces `target` everywhere in nested lists / tuples / dict values. |
| `batch_map_replace(data, mapping)` | Maps values through a `{old: new}` dict across nested structures. |

Other source files:

- `src/scorer.py` – discovers and runs unit tests, groups them by module, computes pass rates and scores.
- `src/cli.py` – command-line interface, submission bookkeeping and report output.
- `src/__main__.py` – enables `python -m src`.

## 3. Testing Methods

Unit tests are stored in `tests/` (files named `test_*.py`) and cover normal,
abnormal and boundary scenarios for each functional module. Each test file
corresponds to one functional module for scoring purposes.

Run the tests directly with the standard library:

```bash
python -m unittest discover -s tests -t tests
```

## 4. Command-Line Usage

One command runs the tests and prints the score report:

```bash
python -m src
```

Options:

| Option | Description |
|--------|-------------|
| `--employee-id ID` | Employee ID of the submitter (archived in the report). |
| `--name NAME` | Name of the submitter. |
| `--tests-dir DIR` | Directory containing unit tests (default: `tests/`). |
| `--output FILE` | Write the full JSON report (submission + scores + outcomes) to FILE. |
| `--demo` | Print sample output of every function before the tests run. |

Example:

```bash
python -m src --employee-id E1001 --name "Alice Zhang" --output reports/alice.json
```

Exit codes: `0` all tests passed, `1` some tests failed or errored, `2` the tests directory was not found.

## 5. Score Calculation

- Each module's pass rate = passed tests / total tests.
- Module score = pass rate × 100 (two decimals).
- Total score = mean of all module scores (two decimals).

## 6. FAQ

**Q: The report says `tests directory not found`.**
Run the command from the project root, or pass `--tests-dir` with the correct path.

**Q: `filter_data` keeps items that match my condition, but I want to drop them.**
Negate your condition, e.g. `filter_data(data, lambda x: not is_bad(x))`.

**Q: Why are `compare_numbers` calls rejecting my input?**
Only real numbers (`int`, `float`, `Decimal`, `Fraction`) are accepted; `bool` and strings raise `TypeError`. NaN raises `ValueError`.

**Q: Can I run only one module's tests?**
Yes: `python -m unittest tests.test_utils` style invocations work once the test file is selected, or pass a file-specific path with `-s`.

**Q: Does `recursive_replace` change my original data?**
No. A new structure of the same type is returned.
