# Data Processing and Automated Testing Platform

A localized, standard-library-only Python platform for common data processing
operations, automated unit testing and local score feedback. It is driven
entirely by the command line, so it can be integrated into CI/CD pipelines or
data pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

```bash
python --version   # should print Python 3.10.x or newer
```

Run all commands from the project root directory (the directory that contains
`src/` and `tests/`).

## 2. Project Layout

```
project-root/
├── src/
│   ├── __init__.py     # package marker
│   ├── __main__.py     # enables `python -m src`
│   ├── utils.py        # data processing module
│   ├── scoring.py      # local scoring script and report generation
│   ├── cli.py          # command-line interface
│   └── README.md       # this document
├── tests/              # unit tests (test_*.py), one group per function
└── results/            # generated score reports (created on demand)
```

## 3. Module Description

The data processing module is `src/utils.py`. It exposes:

| Function | Signature | Description |
|----------|-----------|-------------|
| `compare_numbers` | `compare_numbers(a, b) -> int` | Returns `-1`, `0` or `1`. Accepts int/float only. |
| `filter_data` | `filter_data(data, condition) -> list` | Keeps items for which `condition(item)` is truthy. |
| `create_adder` | `create_adder(n) -> callable` | Returns a function `x -> x + n`. |
| `extract_unique` | `extract_unique(data) -> list` | Removes duplicates, keeping first-occurrence order. |
| `recursive_replace` | `recursive_replace(data, target, replacement)` | Replaces `target` in nested lists, tuples and dict values. |
| `batch_map_replace` | `batch_map_replace(data, mapping)` | Replaces every element found as a key of `mapping` (old -> new). |

Example:

```python
from src import utils

utils.compare_numbers(1, 2)                          # -1
utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0)  # [2, 4]
utils.create_adder(5)(10)                            # 15
utils.extract_unique([3, 1, 3, 2, 1])                # [3, 1, 2]
utils.recursive_replace({"a": ["x", "x"]}, "x", "y") # {"a": ["y", "y"]}
utils.batch_map_replace(["red", "blue"], {"red": "RED"})  # ["RED", "blue"]
```

## 4. Testing Methods

Unit tests live in the `tests/` directory and cover normal, abnormal and
boundary scenarios for each function. Run them with:

```bash
python -m src.cli test
```

The exit code is `0` when all tests pass and `1` otherwise, which makes the
command suitable for CI pipelines.

## 5. Scoring and Feedback

The scoring script runs the whole test suite and reports:

- pass rate per module and per processing function,
- a total score out of 100 (average of the function scores),
- a JSON report saved to `results/` containing the participant identity,
  a submission ID and the generation time.

Run it with:

```bash
python -m src.cli score --employee-id E001 --name "Alice"
```

## 6. Command-Line Usage

| Command | Purpose |
|---------|---------|
| `python -m src.cli demo` | Print example output of every processing function. |
| `python -m src.cli test` | Run all unit tests with verbose output. |
| `python -m src.cli score [--employee-id ID] [--name NAME] [--output-dir DIR]` | Run tests, print and save the score report. |
| `python -m src.cli all [--employee-id ID] [--name NAME] [--output-dir DIR]` | Run demo, tests and scoring in sequence. |

Options:

- `--employee-id`: employee ID recorded in the report (used in the file name).
- `--name`: participant name recorded in the report.
- `--output-dir`: directory for JSON reports (default: `results/` in the project root).

## 7. FAQ

**Q: Why does `python src/cli.py` fail with import errors?**
Run the platform as a module from the project root: `python -m src.cli`.
This ensures the `src` package is importable.

**Q: Why is `compare_numbers` raising `TypeError`?**
It only accepts `int` and `float` values. Strings, booleans and other types are
rejected on purpose. `NaN` raises `ValueError`.

**Q: How are duplicates detected by `extract_unique`?**
Hashable items are compared through a set; unhashable items (such as dicts or
lists) are compared with `==`. The first occurrence of each element is kept.

**Q: What does `recursive_replace` change?**
It replaces matching values inside lists, tuples and dict values. Dict keys are
never modified, and the container type of the input is preserved.

**Q: What format does `batch_map_replace`'s mapping use?**
A dict whose keys are the elements to find and whose values are their
replacements, e.g. `{"old": "new"}`. Only dict values and sequence items are
processed; the mapping must be a `dict` or a `TypeError` is raised.

**Q: Where are the scores saved?**
As JSON files in `results/` (or the directory given by `--output-dir`). The file
name includes the employee ID and the first eight characters of the submission
ID.

**Q: The score is lower than expected. What should I check?**
Run `python -m src.cli test` to see which tests fail. Each test class maps to one
processing function, so the failing class tells you which function to fix.

**Q: Can I use the platform without the scoring script?**
Yes. Use `python -m src.cli demo` or import `src.utils` directly.
