# Localized Data Processing and Automated Testing Platform

A standard-library-only Python platform for common data processing operations,
with automated unit tests and local score reporting. Everything runs from the
command line, so it can be integrated into CI/CD or data pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

Check your version:

```bash
python --version
```

## 2. Project Layout

```
project_root/
├── src/
│   ├── README.md      # this document
│   ├── utils.py       # data processing module
│   ├── scoring.py     # local scoring and report generation
│   └── main.py        # command-line entry point
├── tests/             # unit tests (test_<module>.py)
└── reports/           # archived JSON score reports (created on demand)
```

## 3. Module Description

`src/utils.py` provides:

| Function | Returns | Description |
| --- | --- | --- |
| `compare_numbers(a, b)` | `-1`, `0`, `1` | Numeric comparison for sorting and threshold checks. Raises `TypeError` for non-numbers and `ValueError` for NaN. |
| `filter_data(data, condition)` | `list` | Keeps items for which `condition(item)` is truthy. |
| `create_adder(n)` | `callable(x)` | Returns a function that adds `n` to its argument. |
| `extract_unique(data)` | `list` | Removes duplicates while keeping first-occurrence order. |
| `recursive_replace(data, target, replacement)` | same kind as `data` | Replaces every element equal to `target` in nested lists, tuples and dict values. Dict keys are not changed. |
| `batch_map_replace(data, mapping)` | same kind as `data` | Replaces elements found in the `mapping` dict in one pass (no chained replacement). Dict keys are not changed. |

`src/scoring.py` runs every `tests/test_<module>.py` file, computes pass
rates per module, and produces a total score from 0 to 100. Each module has
equal weight.

`src/main.py` is the command-line entry point.

## 4. Testing Methods

Run all unit tests:

```bash
python src/main.py test
```

Each module should have its own test file in `tests/` named
`test_<module>.py` (for example `tests/test_utils.py`). Tests should cover
normal, abnormal and boundary cases.

## 5. Command-Line Usage

Global identity options must be placed before the sub-command:

```bash
python src/main.py --user-id E001 --name Alice <command> [options]
```

| Command | Purpose |
| --- | --- |
| `demo` | Print examples of every data processing function. |
| `test` | Run all unit tests in `tests/` with verbose output. |
| `score [--output-dir DIR] [--no-save]` | Compute module pass rates and total score, print a table, and save a JSON report (default directory: `reports/`). |
| `all [--output-dir DIR] [--no-save]` | Run demo, tests and scoring in one command. |

Exit codes: `demo`, `test` and `all` return `0` on success and `1` on failure.
`score` returns `0` after printing the report.

Examples:

```bash
python src/main.py --user-id E001 --name Alice all
python src/main.py --user-id E001 --name Alice score --output-dir reports
python src/main.py score --no-save
```

## 6. Score Report

The score report includes, for each module:

- total number of tests,
- passed, failed, errored and skipped counts,
- pass rate,
- module score (pass rate × 100).

The total score is the average of the module scores. The JSON report also
contains `user_id`, `name` and a timestamp, which helps with team
collaboration and result archiving.

## 7. FAQ

**Q: The command says "Tests directory not found".**
A: Create a `tests/` directory at the project root (the parent of `src/`) and
add `test_<module>.py` files.

**Q: The score is 0 and no modules are listed.**
A: No `test_*.py` files were found in `tests/`.

**Q: A module shows a load error.**
A: The test file failed to import. Check for syntax errors and make sure it
imports `utils` directly (the `src/` directory is added to `sys.path`
automatically).

**Q: Can I run the program from another directory?**
A: Yes. Paths are resolved relative to the location of `main.py`, so
`python /path/to/project/src/main.py ...` works from any working directory.

**Q: Does the platform need a network or GUI?**
A: No. It uses only the Python standard library and runs entirely in the
command line.

**Q: How do I avoid writing report files?**
A: Add `--no-save` to the `score` or `all` command.
