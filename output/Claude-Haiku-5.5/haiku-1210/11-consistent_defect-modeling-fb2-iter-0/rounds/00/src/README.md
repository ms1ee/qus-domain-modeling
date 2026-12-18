# Localized Data Processing and Automated Testing Platform

A standard-library-only Python 3.10 platform for common data processing
operations, automated unit testing and local score feedback. It is fully
driven from the command line, so it can be integrated into CI/CD or data
pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

```bash
python --version        # must be 3.10+
cd <project-root>       # the directory that contains src/ and tests/
```

## 2. Project Layout

```
src/
  __init__.py       platform name and version
  utils.py          data processing functions
  submission.py     submitter identity and submission records
  scoring.py        test runner, pass-rate and score calculation
  cli.py            command-line entry point
  README.md         this document
tests/              unit tests (managed by the team)
results/            archived score reports (created automatically)
```

## 3. Module Description

| Function | Description |
|---|---|
| `compare_numbers(a, b)` | Returns -1 / 0 / 1 for numeric comparison. |
| `filter_data(data, condition)` | Returns the items for which `condition(item)` is true. |
| `create_adder(n)` | Returns a function `x -> x + n`. |
| `extract_unique(data)` | Returns elements that occur exactly once, in original order. |
| `recursive_replace(data, target, replacement)` | Replaces `target` inside nested lists, tuples and dict values. Returns the same kind. |
| `batch_map_replace(data, mapping)` | Applies a mapping dict (or a list of mapping dicts applied in order) to the data. Returns the same kind. |

Import example:

```python
from src.utils import compare_numbers, batch_map_replace
```

## 4. Testing Methods

Unit tests live in `tests/` and use the standard `unittest` framework.
Each functional module should have its own test file named
`test_<function_name>.py` (for example `tests/test_filter_data.py`) so that
the scorer can assign results to modules. Tests should cover normal,
abnormal and boundary scenarios.

Run all tests:

```bash
python -m unittest discover -s tests -t tests -p "test*.py"
```

## 5. Command-Line Usage

All commands are run from the project root.

| Command | Purpose |
|---|---|
| `python -m src.cli demo` | Runs every function with sample data. |
| `python -m src.cli test` | Runs all unit tests; exit code 0 means all passed. |
| `python -m src.cli score` | Runs tests, prints module scores and total score, archives the result. |
| `python -m src.cli all` | Demo + tests + score in one command. |

Identity marking (optional) for team collaboration and archiving:

```bash
python -m src.cli all --employee-id E1001 --name "Alice Zhang"
python -m src.cli score --employee-id E1001 --name "Alice Zhang" --output-dir results
```

Each archive is a JSON file named `<identity>_<submissionId>.json` containing
the submission record (ID, UTC timestamp, identity mark), the score report and
per-test outcomes.

## 6. Scoring

Each functional module has a score of `pass rate x 100`. The total score is
the average of all module scores. Tests that cannot be mapped to a module are
reported as unassigned and do not affect the score.

## 7. FAQ

**Q: `No tests found in tests/.`**
A: Make sure the `tests/` directory exists in the project root and contains
files named `test*.py`.

**Q: `ModuleNotFoundError: No module named 'src'`**
A: Run commands from the project root with `python -m src.cli ...`.

**Q: Why is a module score 0?**
A: No test file matched the module name, or all its tests failed. Check that
the test file name contains the function name.

**Q: Which Python version is required?**
A: Python 3.10 or newer. Only the standard library is used.

**Q: What does `filter_data` return when the condition is true?**
A: It keeps the items for which the condition is true and drops the others.
