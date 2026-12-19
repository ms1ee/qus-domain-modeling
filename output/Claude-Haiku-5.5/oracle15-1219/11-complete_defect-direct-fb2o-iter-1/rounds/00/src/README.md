# Data Processing and Automated Testing Platform

A localized, standard-library-only Python platform for common data processing
operations and automated verification. It runs entirely from the command line,
so it can be used directly or integrated into CI/CD and data pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

```bash
python --version      # should print Python 3.10+
```

Project layout:

```
src/
  utils.py     data processing functions
  scorer.py    local scoring and reporting script
  main.py      command-line entry point
  README.md    this document
tests/         unit test modules (test_*.py)
```

## 2. Module Description

`src/utils.py` provides:

| Function | Description |
|----------|-------------|
| `compare_numbers(a, b)` | Returns -1, 0 or 1. Accepts int/float (not bool). Raises `TypeError` for non-numbers and `ValueError` for NaN. |
| `filter_data(data, condition) -> list` | Keeps items for which `condition(item)` is truthy. |
| `create_adder(n) -> callable(x)` | Returns a function adding `n` to its numeric argument. |
| `extract_unique(data) -> list` | Removes duplicates, keeping first-occurrence order. Works with unhashable items. |
| `recursive_replace(data, target, replacement)` | Replaces matching values in nested lists, tuples and dicts (dict values only; keys are kept). Returns the same kind of structure. |
| `batch_map_replace(data, mapping)` | Replaces many values in one pass using a dict `mapping`. A tuple/list/set key groups several elements that map to the same value. Returns the same kind of structure. |

Inputs are never modified; new structures are returned.

## 3. Testing Methods

Unit tests live in `tests/` and cover normal, abnormal and boundary cases.
Each `test_*.py` file corresponds to one functional module.

Run all tests:

```bash
python src/main.py test
```

Or with the standard library directly:

```bash
python -m unittest discover -s tests -t tests
```

## 4. Command-Line Usage

General form:

```bash
python src/main.py [--user-id ID] [--name NAME] [command] [options]
```

| Command | Purpose |
|---------|---------|
| `run` | Print a demonstration of all data processing functions. |
| `test` | Run all unit tests; exit code 0 on success, 1 on failure. |
| `score [--output FILE]` | Run tests per module, print pass rates and total score, optionally archive JSON. |
| `all [--output FILE]` | Run `run`, `test` and `score` (default when no command is given). |

Identity options `--user-id` and `--name` must be placed before the command.

Examples:

```bash
python src/main.py
python src/main.py --user-id E1024 --name Alice test
python src/main.py --user-id E1024 --name Alice score --output reports/E1024.json
```

### Scoring

Each test module is scored as `passed / total * 100`. The total score is the
average of all module scores. Archived JSON reports include the user ID, name
and timestamp for result tracking.

## 5. FAQ

**Q: `ModuleNotFoundError: No module named 'utils'`**
Run the program through `src/main.py` or make sure `src/` is on `PYTHONPATH`.
The entry point adds `src/` to the import path automatically.

**Q: The score shows 0 for a module.**
The module has no tests or failed to import. Run `python src/main.py test` to
see the detailed error.

**Q: Which Python version is required?**
Python 3.10 or newer. Only the standard library is used.

**Q: Why are my identity values not in the report?**
Place `--user-id` and `--name` before the command name, for example
`python src/main.py --user-id E1 score`.

**Q: Can I use the functions in my own scripts?**
Yes. Add `src/` to `sys.path` and call `import utils`.
