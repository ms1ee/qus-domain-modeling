# Localized Data Processing and Automated Testing Platform

A standard-library-only Python 3.10 platform for common data processing
operations, automated unit testing, and local score feedback. It is driven
entirely from the command line, so it can be integrated into CI/CD or data
pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

Run all commands from the project root (the directory that contains `src/`
and `tests/`):

```bash
python --version
```

## 2. Project Layout

```
src/
  __init__.py      package marker
  __main__.py      entry point for `python -m src`
  cli.py           command-line interface
  config.py        platform name, version, paths
  models.py        User, Submission, ModuleScore, ScoreReport, ...
  scoring.py       per-module test execution, pass rates, report archiving
  utils.py         data processing module
  README.md        this document
tests/             unit tests (test_<module>.py), one file per module
reports/           archived score reports (created on demand)
```

## 3. Module Description

All functions live in `src/utils.py`.

| Function | Description |
|----------|-------------|
| `compare_numbers(a, b)` | Returns `-1`, `0` or `1`. Raises `TypeError` for non-numbers (booleans are rejected) and `ValueError` for NaN. |
| `filter_data(data, condition)` | Returns a new list with the items for which `condition(item)` is truthy. Raises `TypeError` for a non-iterable `data` or non-callable `condition`. |
| `create_adder(n)` | Returns a function `f(x)` that returns `x + n`. |
| `extract_unique(data)` | Returns the elements that occur exactly once, in their original order. Works with unhashable elements too. |
| `recursive_replace(data, target, replacement)` | Replaces every occurrence of `target` inside nested lists, tuples and dict values. Dict keys are kept. Returns the same kind of structure as the input. A single value is returned replaced or unchanged. |
| `batch_map_replace(data, mapping)` | Replaces elements according to `mapping` (a dict of `old -> new`) in a single pass, without chaining. Works on nested structures in the same way as `recursive_replace`. |

Examples:

```python
from src.utils import (
    compare_numbers, filter_data, create_adder,
    extract_unique, recursive_replace, batch_map_replace,
)

compare_numbers(3, 5)                          # -1
filter_data([1, 2, 3, 4], lambda x: x % 2)     # [1, 3]
create_adder(10)(5)                            # 15
extract_unique(["a", "b", "a", "c"])           # ["b", "c"]
recursive_replace({"k": [1, 2, 1]}, 1, 9)      # {"k": [9, 2, 9]}
batch_map_replace(["cat", "dog"], {"cat": "kitten", "dog": "puppy"})
                                               # ["kitten", "puppy"]
```

## 4. Testing Methods

Unit tests live in `tests/` and cover normal, abnormal and boundary cases.
Each functional module has its own `tests/test_<module>.py` file.

Run all tests:

```bash
python -m unittest discover -s tests -t tests -v
```

## 5. Command-Line Usage

```bash
python -m src [command] [--employee-id ID] [--name NAME] [--report-dir DIR]
```

Commands:

| Command | Behaviour |
|---------|-----------|
| `all` (default) | Runs all unit tests, then computes and archives the score report. |
| `test` | Runs all unit tests only. |
| `score` | Computes per-module pass rates and scores, then archives the report. |
| `info` | Shows platform name, version and the available functions. |

Options:

- `--employee-id`: employee ID of the submitter (default `anonymous`).
- `--name`: name of the submitter (default `anonymous`).
- `--report-dir`: where JSON reports are written (default `reports/`).
- `--version`: print the platform version.

Examples:

```bash
python -m src
python -m src test
python -m src score --employee-id E1001 --name "Alice"
python -m src all --employee-id E1001 --name "Alice" --report-dir out/
echo $?   # 0 when all unit tests passed, 1 otherwise
```

## 6. Score Feedback

Each test file corresponds to one module. For every module the scorer
records the number of passed, total and skipped tests:

- `pass_rate = passed / total`
- `score = pass_rate * 100`
- `total score = average of all module scores` (0 to 100)

A JSON report is written to `reports/score_report_<submissionId>.json`. It
contains the submission ID, submission time, the submitter's employee ID and
name, the total score and the per-module scores. The same summary is printed
to the console.

## 7. FAQ

**Q: The command fails with `No module named src`.**
Run the command from the project root, where `src/` is located.

**Q: No modules are scored.**
The scorer looks for `tests/test_*.py`. Make sure the test files exist.

**Q: A module shows a score of 0.**
Either it has no tests, or the test file failed to import. Run
`python -m src test` to see the error details.

**Q: Why are the employee ID and name required?**
They are not strictly required, but they identify the submission in the
archived report. Pass them with `--employee-id` and `--name`.

**Q: `compare_numbers` raised `TypeError`.**
Only real numbers (`int`, `float`, `Fraction`, `Decimal`) are accepted.
Strings and booleans are rejected.

**Q: Can `batch_map_replace` chain replacements (`a -> b -> c`)?**
No. Each element is replaced at most once, in a single pass.
