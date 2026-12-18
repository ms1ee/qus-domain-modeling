# DataOps Local Platform

A localized data processing and automated testing platform. It is implemented
with the Python 3.10 standard library only, and is driven entirely from the
command line so it can be used in CI/CD or data pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

Run every command from the project root (the directory that contains `src/`
and `tests/`).

## 2. Module Description

`src/utils.py` provides the data processing functions:

| Function | Purpose |
| --- | --- |
| `compare_numbers(a, b)` | Returns -1, 0 or 1 for numeric comparison. |
| `filter_data(data, condition)` | Returns the items for which `condition` is truthy. |
| `create_adder(n)` | Returns a function `x -> x + n`. |
| `extract_unique(data)` | Removes duplicates while keeping first-occurrence order. |
| `recursive_replace(data, target, replacement)` | Replaces matching elements in nested lists, tuples and dict values. |
| `batch_map_replace(data, mapping)` | Replaces elements using an old-to-new mapping in a single pass. |

Other files:

- `src/cli.py` – command-line interface and submission archiving.
- `src/scoring.py` – local scoring script that runs `tests/test_*.py` and
  computes module pass rates and the total score.
- `src/__main__.py` – entry point for `python -m src`.

## 3. Testing Methods

Unit tests live in the `tests/` directory, one file per module, named
`test_<module>.py`. Each file should cover normal, abnormal and boundary cases.

The scoring script runs them automatically:

```
python -m src
```

Each test file counts as one module. A module's score is its pass rate, and
the total score is the mean of module pass rates scaled to 0–100.

## 4. Command-Line Usage

```
python -m src --version
python -m src --demo
python -m src --employee-id E1001 --name "Alice" --output archive/E1001.json
python -m src --tests-dir path/to/tests
```

| Option | Description |
| --- | --- |
| `--employee-id` | Employee ID of the submitter, recorded in the archive. |
| `--name` | Name of the submitter, recorded in the archive. |
| `--output` | Writes the submission and score report as JSON. |
| `--tests-dir` | Overrides the test directory (default `tests/`). |
| `--demo` | Prints example output of every utility function. |

The exit code is `0` when every test passes and `1` otherwise, so the command
can gate a CI pipeline.

## 5. FAQ

**Q: The score is 0.0 and no modules are listed.**
A: No `test_*.py` files were found. Check the `tests/` directory or pass
`--tests-dir`.

**Q: A module shows an error instead of a failure.**
A: The test file could not be imported or raised an unexpected exception.
The details section shows the last line of the traceback.

**Q: Why does `extract_unique` treat `1`, `True` and `1.0` as duplicates?**
A: Uniqueness follows Python equality and hashing, so these values are equal.

**Q: Can I pass a non-numeric value to `create_adder`?**
A: No. It raises `TypeError`. Booleans are also rejected.
