# Data Processing & Automated Testing Platform

A localized, standard-library-only Python 3.10 platform for common data
processing operations, automated unit testing, and local score feedback.
Everything is driven from the command line, so it can be used in CI/CD or
data pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer (no third-party packages required).
- Clone or copy the project so that the layout is:

```
project/
  src/      # source code (utils.py, scoring.py, main.py)
  tests/    # unit tests, one file per module: test_<module>.py
  reports/  # JSON score reports (created automatically)
```

## 2. Modules

| Module | Function | Description |
|---|---|---|
| Numeric Comparator | `utils.compare_numbers(a, b)` | Returns -1/0/1. Raises `TypeError` for non-numbers and `ValueError` for NaN. |
| Conditional Filter | `utils.filter_data(data, condition)` | Returns a new list with the items for which `condition` is truthy removed (others kept, in order). |
| Dynamic Adder Generator | `utils.create_adder(n)` | Returns a function `x -> x + n`. |
| Unique List Extractor | `utils.extract_unique(data)` | Returns elements occurring exactly once, keeping order. |
| Recursive Replacer | `utils.recursive_replace(data, target, replacement)` | Replaces `target` in nested lists, tuples and dict values. |
| Batch Mapper & Replacer | `utils.batch_map_replace(data, mapping)` | Maps many elements at once using a dictionary. |

Each function accepts a single value or a collection where specified, and
returns the same kind of structure it received.

## 3. Testing Methods

Unit tests live in `tests/` and are named `test_<module>.py`, covering normal,
abnormal and boundary scenarios.

- Run everything and get a score report:
  `python src/main.py`
- Run only the tests with the standard library:
  `python -m unittest discover -s tests -t tests`

## 4. Command-Line Usage

```
python src/main.py [options]

  --employee-id ID   Employee ID for the submission (default: anonymous)
  --name NAME        Submitter name (default: anonymous)
  --output-dir DIR   Where JSON reports are written (default: ./reports)
  --no-demo          Skip the function demonstration
  --no-report        Do not write a JSON report
  --strict           Exit with code 1 unless the total score is 100
  --version          Print platform name and version
```

Example:

```
python src/main.py --employee-id E1001 --name "Alice" --strict
```

Scoring: each of the six modules is worth 100/6 points. A module's score is
its test pass rate multiplied by its weight. The total score is the sum.

## 5. FAQ

**Q: Why is a module scored 0 and marked "(missing)"?**
The corresponding `tests/test_<module>.py` file was not found.

**Q: What does "passed" mean for skipped tests?**
Skipped tests are not counted as passed.

**Q: How should `filter_data` be interpreted?**
Items for which the condition returns a truthy value are dropped (e.g. flagged bad records); the rest are kept in order. To keep matching items instead, negate the condition, e.g. `filter_data(data, lambda x: not pred(x))`.

**Q: Where are reports stored?**
In `reports/` by default, or in the directory given by `--output-dir`.

**Q: Which Python version is required?**
Python 3.10 or newer.
