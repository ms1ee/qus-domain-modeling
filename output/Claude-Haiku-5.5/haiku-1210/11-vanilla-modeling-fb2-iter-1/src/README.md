# Data Processing & Automated Testing Platform

A localized, standard-library-only Python 3.10 platform for common data
processing operations, automated unit testing, and local score feedback.
There is no graphical interface; everything runs from the command line, so it
can be wired into CI/CD or data pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer (no third-party packages required).
- Clone or copy the project so that the layout looks like this:

```
project-root/
├── src/        # platform source code (this directory)
└── tests/      # unit tests (managed uniformly here)
```

- Verify the interpreter:

```
python --version
```

## 2. Module Description

All data processing functions live in `src/utils.py`:

| Function | Purpose |
|---|---|
| `compare_numbers(a, b)` | Returns `-1`, `0` or `1`. Raises `TypeError` for non-numbers and `ValueError` for NaN. |
| `filter_data(data, condition)` | Returns a new list with items for which `condition(item)` is truthy. |
| `create_adder(n)` | Returns a function `x -> x + n`. |
| `extract_unique(data)` | Returns unique elements in first-occurrence order (works with unhashable items). |
| `recursive_replace(data, target, replacement)` | Replaces `target` in nested lists, tuples and dict values. Returns the same kind of structure. |
| `batch_map_replace(data, mapping)` | Replaces each element found in `mapping` (a dict) in a single pass, recursing into containers. |

Supporting modules:

- `src/cli.py` – command-line interface (`python -m src`).
- `src/scoring.py` – discovers and runs the tests in `tests/`, computes per-module
  pass rates and scores, formats and archives score reports.
- `src/__main__.py` – enables `python -m src`.

## 3. Testing Methods

Unit tests are written with the standard `unittest` framework and placed in
`tests/`. Each functional module should have its own test file named after it
(for example `tests/test_compare_numbers.py`), covering normal, abnormal and
boundary scenarios. Test files should import the code via `src.utils`.

Run only the unit tests:

```
python -m src test
```

## 4. Command-Line Usage

```
python -m src [command] [--employee-id ID] [--name NAME] [--output PATH] [--no-archive]
```

Commands:

| Command | Behaviour |
|---|---|
| `all` (default) | Shows the demo, runs all unit tests verbosely, prints the score report and archives it. Exit code `0` only if all tests pass. |
| `demo` | Prints example output for each data processing operation. |
| `test` | Runs the unit tests verbosely. Exit code `0` if all tests pass, `1` otherwise. |
| `score` | Runs the unit tests silently, prints the score report and archives it. |

Options:

- `--employee-id ID` – employee ID that identifies the submission.
- `--name NAME` – user name that identifies the submission.
- `--output PATH` – write the JSON score report to this path.
- `--no-archive` – do not write any report file.
- `--version` – print the platform version.

Examples:

```
python -m src
python -m src score --employee-id E1024 --name "Alice Zhang"
python -m src test
python -m src score --employee-id E1024 --output reports/e1024.json
```

By default, reports are archived to `reports/score_<employee-id>_<timestamp>.json`
under the project root.

## 5. Scoring

Six modules each contribute an equal share of 100 points (about 16.67 each).
For every module:

```
module score = (passed tests / total tests) × module share
total score  = sum of module scores
```

Tests are mapped to modules by their file name (the first dotted id segment that
contains the module name, such as `test_compare_numbers`).

## 6. FAQ

**Q: Why does `python -m src` fail with "No module named src"?**
Run the command from the project root (the directory that contains `src/`).

**Q: The score for a module is 0 even though I wrote tests.**
Check that the test file name contains the module's function name (e.g.
`test_extract_unique.py`) and that `tests/` is directly under the project root.

**Q: Tests cannot import the functions.**
Import with `from src.utils import compare_numbers` (the project root is added to
`sys.path` automatically when running through the platform).

**Q: Where are the archived reports stored?**
In `reports/` under the project root unless `--output` is given. Use
`--no-archive` to skip writing files.

**Q: How do I use the exit code in CI?**
`python -m src test` returns `0` only when every test passes, so it can gate a
pipeline step directly.
