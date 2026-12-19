# Data Processing & Automated Testing Platform

A localized, standard-library-only Python platform for common data
processing operations, with automated unit tests and local score feedback.
Everything runs from the command line, so it can be dropped into CI/CD or
data pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

Verify your interpreter:

```bash
python --version
```

## 2. Project Layout

```
project-root/
├── src/
│   ├── main.py              # CLI entry point (demo, tests, scoring, report)
│   ├── scoring.py           # Test runner and module score calculation
│   ├── models.py            # Data models (identity, run, scores, report)
│   ├── README.md            # This document
│   └── utils/               # Data processing module
│       ├── __init__.py
│       ├── numeric_comparator.py
│       ├── conditional_filter.py
│       ├── dynamic_adder.py
│       ├── unique_extractor.py
│       └── replacer.py
└── tests/                   # Unit tests (managed centrally)
```

## 3. Module Description

| Module | Function | Behaviour |
|---|---|---|
| Numeric Comparator | `utils.compare_numbers(a, b)` | Returns `-1`, `0` or `1`. Raises `TypeError` for non-numbers and `ValueError` for NaN. |
| Conditional Filter | `utils.filter_data(data, condition)` | Returns a new list of items for which `condition(item)` is truthy, in original order. |
| Dynamic Adder | `utils.create_adder(n)` | Returns a function `add(x)` that returns `x + n`. |
| Unique Extractor | `utils.extract_unique(data)` | Returns the elements occurring exactly once, preserving order. |
| Recursive Replacer | `utils.recursive_replace(data, target, replacement)` | Replaces matching leaves inside lists, tuples and dict values. Returns the same kind as the input. |
| Batch Mapper & Replacer | `utils.batch_map_replace(data, mapping)` | Maps every leaf found in `mapping` to its new value. Returns the same kind as the input. |

Inputs are never mutated; new structures are returned.

## 4. Testing Methods

Unit tests live in `tests/`, one file per module, and cover normal,
abnormal and boundary scenarios. They are run with the standard `unittest`
framework through the platform's CLI (see below). To run them directly:

```bash
python -m unittest discover -s tests -t tests
```

## 5. Command-Line Usage

Run the demonstration, all unit tests, and the scoring step in one command:

```bash
python src/main.py --employee-id E1001 --name "Alice"
```

Equivalent module form from the project root:

```bash
python -m src.main --employee-id E1001 --name "Alice"
```

Options:

| Option | Description |
|---|---|
| `--employee-id` | Required. Submitter employee ID. |
| `--name` | Required. Submitter name. |
| `--output-dir` | Directory for JSON score reports (default: `./reports`). |
| `--tests-dir` | Directory containing unit tests (default: `./tests`). |
| `--skip-demo` | Skip the function demonstration. |
| `--strict` | Exit with status `1` if any unit test fails (useful in CI). |

The output shows each module's pass rate and score, the total score out of
100, and the path of the JSON report. Each module is worth an equal share of
100 points, multiplied by its unit-test pass rate. Each report records the
submitter identity, run ID, start/finish timestamps and status.

## 6. FAQ

**Q: Why does a module score 0?**
A: Either its test file is missing or failing, or it has no tests. Run the
tests with `--strict` or the `unittest` command above to see the failures.

**Q: Does `filter_data` keep or drop matching items?**
A: It keeps items for which the condition returns a truthy value. To drop
matching items, negate the condition, for example
`filter_data(data, lambda x: not is_bad(x))`.

**Q: Are the input data structures changed?**
A: No. All replacement and mapping functions return new objects.

**Q: Which Python version is needed?**
A: Python 3.10 or newer. Only the standard library is used.

**Q: Where are the reports stored?**
A: In `./reports/` by default, as `score_report_<runId>.json`.
