# Localized Data Processing and Automated Testing Platform

A standard-library-only Python 3.10 platform for running common data processing
operations locally, verifying them with automated unit tests, and getting a local
score report. Everything runs from the command line, so it can be plugged into
CI/CD or data pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

```bash
python --version   # must be 3.10+
```

Project layout (relevant parts):

```
src/
  utils.py      # data processing functions
  models.py     # domain models (platform, modules, scores, runs, identity)
  scoring.py    # test discovery, scoring and report writing
  main.py       # command-line entry point
  README.md     # this document
tests/          # unit tests (test_<module>.py), managed by the team
reports/        # generated JSON score reports
```

## 2. Module Description

### Data Processing Module (`src/utils.py`)

| Function | Signature | Description |
|----------|-----------|-------------|
| Numeric Comparator | `compare_numbers(a, b)` | Returns `-1`, `0` or `1`. Raises `TypeError` for non-numbers and `ValueError` for NaN. |
| Conditional Filter | `filter_data(data, condition) -> list` | Keeps the items for which `condition(item)` is truthy. To drop matching items, negate the condition. |
| Dynamic Adder Generator | `create_adder(n) -> callable(x)` | Returns a function `x -> x + n`. |
| Unique List Extractor | `extract_unique(data) -> list` | Returns elements occurring exactly once, in original order. |
| Recursive Replacer | `recursive_replace(data, target, replacement)` | Replaces `target` in nested lists, tuples and dict values. Returns the same kind of structure. |
| Batch Mapper & Replacer | `batch_map_replace(data, mapping)` | Replaces many elements at once using a dict (or iterable of pairs) `old -> new`. Returns the same kind of structure. |

Example:

```python
import utils
utils.compare_numbers(3, 5)                          # -1
utils.extract_unique(["a", "b", "a", "c"])           # ['b', 'c']
utils.recursive_replace({"k": [1, 2, 1]}, 1, 9)      # {'k': [9, 2, 9]}
utils.batch_map_replace(["cat", "dog"], {"cat": "feline"})  # ['feline', 'dog']
```

### Scoring (`src/scoring.py`)

- Discovers all `test_*.py` files in `tests/`.
- Groups test results by module: `test_<module>.py` belongs to module `<module>`.
- Module score = pass rate x 100 (skipped and failed tests count as not passed).
- Total score = average of all module scores.
- Overall pass rate = passed tests / all tests.

### Models (`src/models.py`)

Defines the platform, data processing modules, module scores, score reports,
execution runs and user identity used by the scoring and CLI code.

## 3. Testing Methods

Run all unit tests with the CLI:

```bash
python src/main.py test
```

Or with the standard library directly:

```bash
python -m unittest discover -s tests -t tests -v
```

Each functional module should have its own test file under `tests/`
covering normal, abnormal and boundary scenarios.

## 4. Command-Line Usage

All commands are run from the project root.

| Command | Purpose |
|---------|---------|
| `python src/main.py` | Run everything (demo, tests, score report). Same as `run`. |
| `python src/main.py run` | Demo + tests + score report. |
| `python src/main.py test` | Verbose unit test run. |
| `python src/main.py score` | Tests + score report only. |
| `python src/main.py demo` | Print function examples. |
| `python src/main.py info` | Print platform information. |

Identity options can be given to any command to mark the submission:

```bash
python src/main.py run --employee-id E1024 --name "Alice Zhang"
python src/main.py score --employee-id E1024 --name "Alice Zhang"
```

Exit codes: `0` when tests were run and all passed, `1` otherwise. This makes
the command usable as a CI gate.

Each scoring run writes a JSON report (execution record, identity, module
scores, total score) to `reports/`.

## 5. FAQ

**Q: The command says "No tests directory found".**
A: Create the `tests/` directory at the project root, or run the command from
the project root so the path resolves correctly.

**Q: My score is 0 even though some tests pass.**
A: The score is computed per module. If a module has no tests, or any test in it
fails or is skipped, its score is reduced accordingly. Check the per-module table.

**Q: `filter_data` keeps the wrong items.**
A: `filter_data` retains items where the condition is true. To remove items
that match a rule, negate the condition.

**Q: Why does `compare_numbers` raise an error for some inputs?**
A: Only real numbers are accepted (booleans are rejected), and NaN has no defined
ordering, so it raises `ValueError`.

**Q: Can I run the platform inside a pipeline?**
A: Yes. Use `python src/main.py score ...` and check the exit code, or read the
JSON file written to `reports/`.

**Q: Which Python version is required?**
A: Python 3.10 or newer. Only the standard library is used.
