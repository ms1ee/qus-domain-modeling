# Localized Data Processing & Automated Testing Platform

A standard-library-only Python 3.10 platform for common data processing
operations, automated unit testing, and local quality scoring. Everything is
driven from the command line, so it can be integrated into CI/CD or data
pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

```bash
python --version   # must be 3.10+
```

Project layout:

```
src/
  utils.py     Data processing module
  scoring.py   Test discovery, scoring and report generation
  cli.py       Command-line entry point
  README.md    This document
tests/         Unit tests (one file per module, e.g. test_utils.py)
reports/       Archived score reports (created automatically)
```

## 2. Module Description

### `utils` (Data Processing Module)

| Function | Signature | Description |
|---|---|---|
| Numeric Comparator | `compare_numbers(a, b)` | Returns -1, 0 or 1. Raises `TypeError` for non-numbers (booleans excluded), `ValueError` for NaN. |
| Conditional Filter | `filter_data(data, condition) -> list` | Keeps items for which `condition(item)` is truthy. |
| Dynamic Adder Generator | `create_adder(n) -> callable(x)` | Returns a function adding `n` to its argument. |
| Unique List Extractor | `extract_unique(data) -> list` | Removes duplicates, preserving first-occurrence order. Works with unhashable items. |
| Recursive Replacer | `recursive_replace(data, target, replacement)` | Replaces `target` in nested lists/dicts (dict keys are kept, values are processed). Returns the same kind as `data`. |
| Batch Mapper & Replacer | `batch_map_replace(data, mapping)` | Maps elements using a dict `{old: new}` or a list of such dicts (groups applied in order). Returns the same kind as `data`. |

Example:

```python
from utils import compare_numbers, filter_data, create_adder

compare_numbers(3, 5)                      # -1
filter_data([1, 2, 3, 4], lambda x: x % 2 == 0)  # [2, 4]
create_adder(10)(5)                        # 15
```

### `scoring` (Scoring Script)

- Discovers `tests/test*.py`, runs them and groups results by module
  (`tests/test_<module>.py` belongs to module `<module>`).
- Module score = pass rate x 100. Total score = average of module scores.
- Expected modules without tests receive a score of 0.
- Builds a `ScoreReport` with submitter identity, command parameters and timestamp.

### `cli` (Command-Line Interface)

## 3. Testing Methods

Run all tests:

```bash
python src/cli.py test          # concise output
python src/cli.py test -v       # verbose output
```

Or run the unit tests directly with the standard library:

```bash
python -m unittest discover -s tests -t tests
```

## 4. Command-Line Usage

```bash
python src/cli.py info
python src/cli.py test [-v]
python src/cli.py score [--employee-id ID] [--name NAME] [--json] [--no-save] [--output-dir DIR]
python src/cli.py run [-v] [--employee-id ID] [--name NAME] [--json] [--no-save] [--output-dir DIR]
```

| Command | Purpose |
|---|---|
| `info` | Show platform name, version, modules and commands. |
| `test` | Run all unit tests. Exit code 0 when all pass, 1 otherwise. |
| `score` | Run tests and print the score report; archive it as JSON in `reports/`. |
| `run` | Run tests, print the score report, and exit with 1 if any test fails (CI friendly). |

Identity options:

- `--employee-id` – employee ID of the submitter.
- `--name` – name of the submitter.

These values are written into the archived report together with a unique submission ID.

Exit codes: `0` success, `1` test failures, `2` invalid command-line usage.

## 5. FAQ

**Q: Why does the score show 0 for `utils`?**
No tests were found for it. Make sure `tests/test_utils.py` exists and contains `unittest.TestCase` classes.

**Q: Where are the reports stored?**
In `reports/` at the project root by default, or in the directory given by `--output-dir`. Use `--no-save` to skip archiving.

**Q: Can I use the platform on Windows or macOS?**
Yes. It only uses the Python standard library; use `python` or `py` as the interpreter.

**Q: How do I use it inside a pipeline?**
Call `python src/cli.py run --employee-id $ID --name "$NAME"` and check the exit code.

**Q: `compare_numbers` rejects my value.**
Only real numbers (`int`, `float`, `Fraction`, `Decimal`, ...) are accepted. Strings and booleans are rejected with `TypeError`.

**Q: What does `batch_map_replace` do with a list of mappings?**
Each mapping is treated as one element group and applied in order to the data.
