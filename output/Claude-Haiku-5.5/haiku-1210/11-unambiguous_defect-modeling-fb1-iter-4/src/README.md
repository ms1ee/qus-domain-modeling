# Localized Data Processing and Automated Testing Platform

A standard-library-only Python 3.10 platform for implementing common data
processing operations locally, verifying them with automated unit tests, and
obtaining a local score report. It has no graphical interface and is designed
for command-line use and CI/CD or pipeline integration.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

Run all commands from the project root directory (the directory that contains `src/` and `tests/`):

```
python --version
```

## 2. Project Layout

```
project-root/
├── src/
│   ├── __init__.py      Platform name and version
│   ├── __main__.py      Enables `python -m src`
│   ├── cli.py           Command-line interface
│   ├── scoring.py       Test execution, pass rates, score report
│   ├── utils.py         Data processing functions
│   └── README.md        This document
└── tests/               Unit tests (test_<module>.py)
```

## 3. Module Description

`src/utils.py` provides the data processing functions:

| Function | Signature | Description |
|----------|-----------|-------------|
| Numeric Comparator | `compare_numbers(a, b)` | Returns `-1`, `0` or `1`. Rejects non-numeric input and NaN. |
| Conditional Filter | `filter_data(data, condition) -> list` | Keeps items for which `condition(item)` is truthy. |
| Dynamic Adder Generator | `create_adder(n) -> callable(x)` | Returns a function that adds `n` to its argument. |
| Unique List Extractor | `extract_unique(data) -> list` | Removes duplicates, keeping first-occurrence order. |
| Recursive Replacer | `recursive_replace(data, target, replacement)` | Replaces `target` inside lists, tuples and dict values. Returns the same kind of structure. |
| Batch Mapper & Replacer | `batch_map_replace(data, mapping)` | Replaces every element found as a key of `mapping` with its value. Returns the same kind of structure. |

Notes:
- Booleans are not treated as numbers (`True` is not equal to `1` for replacement purposes).
- Dict keys are never replaced; only dict values are processed.
- Input structures are not modified; new objects are returned.

`src/scoring.py` runs the unit tests in `tests/`. Each `test_<module>.py` file is
one functional module. Every module receives an equal share of 100 points,
multiplied by its pass rate.

## 4. Testing Methods

Run every unit test:

```
python -m src test
```

Run the tests with the local score report:

```
python -m src score
```

Tests can also be run directly with the standard library:

```
python -m unittest discover -s tests -t tests
```

## 5. Command-Line Usage

```
python -m src [command] [--employee-id ID] [--name NAME] [--format text|json] [--output PATH]
```

| Command | Description |
|---------|-------------|
| `run` (default) | Runs the demo, then the tests and prints the score report. |
| `demo` | Prints example calls of every data processing function. |
| `test` | Runs the unit tests with verbose output. |
| `score` | Runs the unit tests and prints the score report. |

Options:

| Option | Description |
|--------|-------------|
| `--employee-id ID` | Employee ID of the submitter, shown in the report. |
| `--name NAME` | Name of the submitter, shown in the report. |
| `--format text\|json` | Report format (default: `text`). |
| `--output PATH` | Also write the report to a file (parent directories are created). |
| `--version` | Show the platform name and version. |
| `--help` | Show usage help. |

Examples:

```
python -m src run --employee-id E1024 --name "Alice Zhang"
python -m src score --format json --output reports/E1024.json --employee-id E1024
python -m src test
```

Exit codes: `0` when every test passes, `1` otherwise (including when no tests are found).

## 6. FAQ

**Q: The score report says no test cases were discovered.**
A: Make sure the `tests/` directory exists in the project root and contains files matching `test_*.py`.

**Q: Why does `python -m src` fail with an import error?**
A: Run the command from the project root, not from inside `src/`. Python 3.10 or newer is required.

**Q: A module shows a score of 0.**
A: The module's test file failed to import or all of its test cases failed. Run `python -m src test` to see the traceback.

**Q: How is the total score computed?**
A: Each test module receives `100 / number_of_modules` points, multiplied by the fraction of its test cases that passed. The total is the sum of the module scores.

**Q: Are skipped tests counted as passed?**
A: No. Skipped tests count as not passed.

**Q: Can I use the platform in a CI/CD pipeline?**
A: Yes. Use `python -m src score --format json --output report.json` and check the exit code.

**Q: Does `compare_numbers` accept strings?**
A: No. It raises `TypeError` for anything other than real numbers (booleans included) and `ValueError` for NaN.
