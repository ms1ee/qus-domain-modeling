# Data Processing and Automated Testing Platform

A local, standard-library-only Python platform for common data processing
operations and automated verification. It is fully command-line driven and
suitable for CI/CD or data pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

```bash
python --version   # should print Python 3.10+
```

Run all commands from the project root directory (the directory that contains `src/` and `tests/`).

## 2. Project Layout

```
src/
  __init__.py          package marker
  main.py              command-line entry point
  scoring.py           per-module test runner and score reporter
  README.md            this document
  utils/
    __init__.py        public API re-exports
    comparator.py      compare_numbers(a, b)
    filters.py         filter_data(data, condition)
    adder.py           create_adder(n)
    unique.py          extract_unique(data)
    replacer.py        recursive_replace(data, target, replacement)
    mapper.py          batch_map_replace(data, mapping)
tests/                 unit tests (one file per module, test_<module>.py)
reports/               archived score reports (created automatically)
```

## 3. Module Description

| Module | Function | Description |
|--------|----------|-------------|
| Numeric Comparator | `compare_numbers(a, b)` | Returns -1, 0 or 1. Raises `TypeError` for non-numeric input (booleans rejected) and `ValueError` for NaN. |
| Conditional Filter | `filter_data(data, condition) -> list` | Keeps items for which `condition(item)` is truthy. |
| Dynamic Adder Generator | `create_adder(n) -> callable(x)` | Returns a function that adds `n` to its argument. |
| Unique List Extractor | `extract_unique(data) -> list` | Removes duplicates while keeping first-occurrence order. Supports unhashable items. |
| Recursive Replacer | `recursive_replace(data, target, replacement)` | Replaces `target` in nested lists, tuples and dict values. Returns the same kind as input. |
| Batch Mapper & Replacer | `batch_map_replace(data, mapping)` | Replaces many values at once using a `{old: new}` dict in a single pass. Returns the same kind as input. |

Usage example:

```python
from utils import compare_numbers, filter_data, create_adder, extract_unique
from utils import recursive_replace, batch_map_replace

compare_numbers(3, 5)                                  # -1
filter_data([1, 2, 3, 4], lambda x: x % 2 == 0)        # [2, 4]
create_adder(10)(5)                                    # 15
extract_unique([3, 1, 3, 2, 1])                        # [3, 1, 2]
recursive_replace({"a": [1, 2]}, 2, 20)                # {"a": [1, 20]}
batch_map_replace(["cat", "dog"], {"cat": "kitty"})    # ["kitty", "dog"]
```

## 4. Testing Methods

All unit tests live in the `tests/` directory and cover normal, abnormal and
boundary scenarios.

Run the full test suite:

```bash
python -m src.main test
```

Or with unittest directly (add `src` to the path):

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
```

## 5. Command-Line Usage

General form:

```bash
python -m src.main [--user-id ID] [--name NAME] COMMAND
```

| Command | Purpose |
|---------|---------|
| `demo` | Print example outputs of every utility. |
| `test` | Run all unit tests. Exit code 0 on success, 1 on failure. |
| `score` | Run tests per module, print pass rates and scores, archive a JSON report. |
| `all` | Run `test` followed by `score`. |

Examples:

```bash
python -m src.main demo
python -m src.main --user-id E1024 --name "Alice" test
python -m src.main --user-id E1024 --name "Alice" score
python -m src.main --user-id E1024 --name "Alice" all
```

### Scoring

- Each module's score = passed tests / total tests × 100.
- Total score = average of all module scores (equal weight).
- Reports are saved to `reports/<user-id>_<timestamp>.json` and include the
  submitter's name and ID, module statistics and the total score.

## 6. FAQs

**Q: Why does `python -m src.main` fail with "No module named src"?**
Run the command from the project root, not from inside `src/`.

**Q: Why does `ModuleNotFoundError: No module named 'utils'` appear?**
Use `python -m src.main`, which automatically adds `src/` to the import path.
If you import the library in your own script, add `src/` to `sys.path` or set `PYTHONPATH=src`.

**Q: A module shows "missing" in the score report.**
The corresponding file `tests/test_<module>.py` does not exist. Each module must have its own test file.

**Q: How are scores computed when a test is skipped?**
Skipped tests are not counted as passed.

**Q: Does the platform need a network or third-party packages?**
No. It uses only the Python 3.10+ standard library.

**Q: What does `recursive_replace` do with dict keys?**
Only values are processed; keys are left unchanged.

**Q: Are input data structures modified?**
No. All functions return new objects and leave the input untouched.
