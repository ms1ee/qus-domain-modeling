# Localized Data Processing and Automated Testing Platform

A local, standard-library-only Python 3.10 platform for common data processing
operations, automated unit testing, and local score feedback. It is driven
entirely from the command line, so it can be integrated into CI/CD jobs or
data pipeline scripts.

## 1. Environment Setup

Requirements:

- Python 3.10 or newer
- No third-party packages are needed.

Recommended layout (project root contains `src/` and `tests/`):

```
project-root/
├── src/
│   ├── __init__.py
│   ├── utils.py        # data processing functions
│   ├── scoring.py      # local scoring script
│   ├── main.py         # command-line entry point
│   └── README.md
└── tests/              # unit tests: test_<module>.py for each module
```

Check your Python version:

```
python --version
```

## 2. Module Description

### 2.1 Data Processing Module (`src/utils.py`)

| Function | Signature | Description |
|----------|-----------|-------------|
| Numeric Comparator | `compare_numbers(a, b) -> int` | Returns `-1`, `0` or `1`. Raises `TypeError` for non-numeric input and `ValueError` for NaN. |
| Conditional Filter | `filter_data(data, condition) -> list` | Keeps items for which `condition(item)` is truthy. |
| Dynamic Adder Generator | `create_adder(n) -> callable` | Returns a function `add(x)` returning `x + n`. |
| Unique List Extractor | `extract_unique(data) -> list` | Removes duplicates, keeping first-occurrence order. Works with unhashable items. |
| Recursive Replacer | `recursive_replace(data, target, replacement)` | Replaces `target` in nested lists, tuples and dicts (dict values only). Returns the same kind of structure. |
| Batch Mapper & Replacer | `batch_map_replace(data, mapping)` | Applies a dict of `old -> new` replacements in a single pass, recursively. Returns the same kind of structure. |

Booleans are compared strictly, so `True` is never confused with `1` during replacement.

### 2.2 Automated Testing (`tests/`)

All unit tests live in the `tests/` directory, one file per functional module
(`tests/test_compare_numbers.py`, `tests/test_filter_data.py`, ...). Each file
covers normal, abnormal and boundary scenarios.

### 2.3 Scoring Script (`src/scoring.py`)

The scoring script runs the tests for every module, counts passed and total
test cases, and computes:

- **Per-module pass rate** = passed / total
- **Overall pass rate** = total passed / total executed
- **Total score** = mean of per-module pass rates × 100 (range 0–100)
- **Detailed score**: one line per module

A module whose test file is missing scores 0 and is flagged in the report.

### 2.4 Command-Line Entry (`src/main.py`)

Prints platform information, the submitter identity (if provided), and the
execution time, then runs the requested command.

## 3. Testing Methods

Run every unit test:

```
python -m src.main test
```

Equivalent standard-library command:

```
python -m unittest discover -s tests -p "test_*.py"
```

## 4. Command-Line Usage

General form:

```
python -m src.main [--employee-id ID] [--name NAME] COMMAND [options]
```

| Command | Purpose |
|---------|---------|
| `run` (default) | Run all unit tests, then print the score report. Use `--output FILE` to archive it. |
| `test` | Run all unit tests with detailed output. |
| `score` | Print the score report only. Use `--output FILE` to archive it. |
| `demo` | Demonstrate every data processing function on sample data. |
| `info` | Show platform information and available modules. |

Examples:

```
python -m src.main --employee-id E1001 --name "Alice" run --output reports/alice.json
python -m src.main score
python -m src.main demo
```

Identity options (`--employee-id`, `--name`) must be placed before the command.
They are printed in the header and written into archived reports.

Exit codes: `run` and `score` return `0` on full score (`run` also requires all
tests to pass), `1` otherwise; `test` returns `0` when all tests pass.

The scoring script can also be run directly:

```
python src/scoring.py
```

## 5. CI/CD Integration

Add the following step to a pipeline:

```
python -m src.main --employee-id "$EMPLOYEE_ID" --name "$SUBMITTER" run --output reports/ci.json
```

A non-zero exit status fails the job.

## 6. FAQ

**Q: Why does `python -m src.main` fail with "No module named src"?**
Run the command from the project root directory, the one that contains `src/`.

**Q: Why is a module scored 0?**
Its test file `tests/test_<module>.py` is missing or contains no test cases.

**Q: Why does `compare_numbers(True, 1)` raise `TypeError`?**
Booleans are rejected as numbers to avoid silent logic errors.

**Q: Does `extract_unique` treat `1` and `1.0` as duplicates?**
Yes, the same as Python equality (`1 == 1.0`).

**Q: Are input data structures modified?**
No. `recursive_replace` and `batch_map_replace` return new containers.

**Q: Can I run the platform without installing anything?**
Yes. Only the Python 3.10+ standard library is used.

**Q: Where are archived reports stored?**
In the path given to `--output`. The parent directory is created automatically.
