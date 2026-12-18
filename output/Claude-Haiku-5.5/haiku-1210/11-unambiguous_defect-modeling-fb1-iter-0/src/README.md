# Localized Data Processing & Automated Testing Platform

A standard-library-only Python 3.10 platform for common data processing operations,
with automated unit tests and a local score report. It is designed to run from the
command line and integrate easily into CI/CD or data pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer (no third-party packages required).
- Operating system: Windows, macOS or Linux.
- Run all commands from the project root directory (the directory that contains `src/` and `tests/`).

```bash
python --version   # should print Python 3.10.x or newer
```

## 2. Project Layout

```
project-root/
├── src/
│   ├── __init__.py      # package marker and version
│   ├── __main__.py      # entry point for `python -m src`
│   ├── utils.py         # data processing functions
│   ├── scoring.py       # test execution, pass rates and score computation
│   ├── cli.py           # command-line interface
│   └── README.md        # this document
└── tests/               # unit tests (test_<module_id>.py files)
```

## 3. Module Description

`src/utils.py` provides the following functions:

| Function | Description |
|----------|-------------|
| `compare_numbers(a, b)` | Returns `-1`, `0` or `1` for numbers `a < b`, `a == b`, `a > b`. Raises `TypeError` for non-numeric input and `ValueError` for NaN. |
| `filter_data(data, condition) -> list` | Keeps the items for which `condition(item)` is truthy. |
| `create_adder(n) -> callable(x)` | Returns a function that adds `n` to its argument. |
| `extract_unique(data) -> list` | Returns unique elements, keeping first-occurrence order. |
| `recursive_replace(data, target, replacement)` | Replaces `target` in nested lists, tuples and dict values. Returns the same kind of object. |
| `batch_map_replace(data, mapping)` | Replaces values according to a `mapping` dict (old -> new) in nested structures. Returns the same kind of object. |

Scoring modules (used for the report):

| Module ID | Display name | Functions covered | Test file |
|-----------|--------------|-------------------|-----------|
| `numeric_comparator` | Numeric Comparator | `compare_numbers` | `tests/test_numeric_comparator.py` |
| `conditional_filter` | Conditional Filter | `filter_data` | `tests/test_conditional_filter.py` |
| `dynamic_adder` | Dynamic Adder Generator | `create_adder` | `tests/test_dynamic_adder.py` |
| `unique_extractor` | Unique List Extractor | `extract_unique` | `tests/test_unique_extractor.py` |
| `recursive_replacer` | Recursive Replacer | `recursive_replace` | `tests/test_recursive_replacer.py` |
| `batch_mapper` | Batch Mapper & Replacer | `batch_map_replace` | `tests/test_batch_mapper.py` |

Each module is worth an equal share of 100 points. A module's score equals
`pass_rate * (100 / 6)`, where `pass_rate` is passed tests divided by total tests
in its test file.

## 4. Testing Methods

Unit tests live in the `tests/` directory and use the standard `unittest` framework.
They cover normal, abnormal and boundary scenarios.

Run all tests:

```bash
python -m unittest discover -s tests -p "test_*.py" -v
```

## 5. Command-Line Usage

Run the full pipeline (tests + scoring) with one command:

```bash
python -m src
```

Options:

| Option | Description |
|--------|-------------|
| `--employee-id ID` | Employee ID for identity marking (default `UNKNOWN`). |
| `--name NAME` | Submitter name (default `Anonymous`). |
| `--format {text,json}` | Output format of the report (default `text`). |
| `--output PATH` | Archive the report to a file (parent directories are created). |
| `--demo` | Print sample results of each data processing function before scoring. |

Examples:

```bash
python -m src --employee-id E1001 --name "Alice Zhang"
python -m src --employee-id E1001 --name "Alice Zhang" --format json --output reports/E1001.json
python -m src --demo
```

Exit codes: `0` when all tests pass (run status `PASSED`), `1` otherwise
(run status `FAILED`, including the case where no tests were found). This makes the
command suitable for CI/CD gates.

## 6. Output

The report contains:

- Run ID, employee ID, name, and overall status.
- Per-module test counts, passed tests, pass rate and score.
- Total score out of 100.

In JSON format the output contains an `execution` object (run metadata) and a
`report` object (module scores and totals).

## 7. FAQ

**Q: The command reports "Tests run: 0".**
A: Make sure you run the command from the project root and that `tests/` contains
files named `test_<module_id>.py` (for example `test_numeric_comparator.py`).

**Q: Why does my module score show 0 even though some tests pass?**
A: A module's score is computed from the tests in its own file. Check that the test
file name matches the module ID listed in section 3.

**Q: Can I run the platform without any options?**
A: Yes. `python -m src` uses default identity values (`UNKNOWN` / `Anonymous`).

**Q: Does the platform need third-party packages?**
A: No. Only the Python 3.10+ standard library is used.

**Q: How do I integrate it into CI?**
A: Call `python -m src --format json --output reports/result.json` and check the exit code.

**Q: What does a non-zero exit code mean?**
A: At least one test failed or errored, or no tests were discovered.
