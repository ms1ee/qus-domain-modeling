# Data Processing & Automated Testing Platform

A local, standard-library-only platform for common data processing operations, with
automated unit tests and local score feedback. It is driven entirely from the command line
so it can be integrated into CI/CD or data pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

Project layout (run all commands from the project root, the directory that contains `src/` and `tests/`):

```
project-root/
├── src/          # source code (this directory)
├── tests/        # unit tests, one file per module: test_<module>.py
└── reports/      # archived JSON score reports (created automatically)
```

## 2. Module Description

All processing functions live in `src/utils.py`:

| Function | Description |
|----------|-------------|
| `compare_numbers(a, b)` | Returns `-1`, `0` or `1`. Raises `TypeError` for non-numeric input and `ValueError` for NaN. |
| `filter_data(data, condition) -> list` | Returns the items for which `condition(item)` is truthy. Raises `TypeError` for non-callable condition or non-iterable data. |
| `create_adder(n) -> callable(x)` | Returns a function that adds `n` to its argument. Raises `TypeError` if `n` is not numeric. |
| `extract_unique(data) -> list` | Returns the elements occurring exactly once, keeping original order. Works with unhashable elements too. |
| `recursive_replace(data, target, replacement)` | Replaces `target` throughout nested lists and dict values. Returns the same kind of structure. |
| `batch_map_replace(data, mapping)` | Applies many replacements in one pass. Returns the same kind of structure. |

### Semantics notes

- `filter_data` keeps items whose condition is true. To drop matching items (e.g. log cleaning),
  negate the condition: `filter_data(logs, lambda l: not is_noise(l))`.
- `recursive_replace` on a dict replaces values only; keys are untouched.
- `batch_map_replace` mapping accepts two forms, which may be mixed in one dict:
  - Direct form `{old: new}` replaces `old` with `new`.
  - Group form `{new: [old1, old2, ...]}` (value is a list, tuple, set or frozenset) replaces every
    element of the group with `new`.
  Replacements are not chained: a replaced value is never replaced again.

Each module has its own unit tests under `tests/` covering normal, abnormal and boundary cases.

## 3. Testing Methods

Run the whole platform (demo, tests and scoring) with one command:

```
python -m src.cli --user-id E1001 --name "Zhang San"
```

Run only the unit tests with the standard library:

```
python -m unittest discover -s tests -t tests -v
```

## 4. Command-Line Usage

```
python -m src.cli [options]
python -m src [options]          # equivalent entry point
```

| Option | Meaning |
|--------|---------|
| `--user-id ID` | Identity such as employee ID, included in the archived report. |
| `--name NAME` | Display name, included in the archived report. |
| `--skip-demo` | Do not print the function demo. |
| `--skip-tests` | Do not run unit tests or scoring. |
| `--report-dir DIR` | Directory for archived reports (default: `reports/` at project root). |
| `--no-archive` | Do not write the JSON report file. |

Exit code: `0` when all tests pass (or tests are skipped), `1` when any test fails or no tests are found.
This makes the command directly usable in CI pipelines.

### Score feedback

The scoring step prints, for each module, the number of tests, passed, failed and skipped tests and
the module pass rate. The TOTAL line gives the overall pass rate as the total score.
A JSON report including the identity, timestamp and details is saved to the report directory
unless `--no-archive` is given.

## 5. FAQ

**Q: `ModuleNotFoundError: No module named 'src'`**
Run the commands from the project root with `python -m`, not `python src/cli.py`.

**Q: Scoring shows "No test files found."**
Make sure the `tests/` directory exists at the project root and test files are named `test_<module>.py`.

**Q: Why does `create_adder` reject strings?**
It only accepts real numbers (booleans are rejected too) to prevent silent misuse.

**Q: Why does `compare_numbers` raise on NaN?**
NaN has no consistent ordering, so a -1/0/1 result would be misleading.

**Q: Can I run the demo only?**
Yes: `python -m src.cli --skip-tests`.

**Q: Where are reports stored?**
In `reports/` at the project root, named `<user-id>_<timestamp>.json`, unless `--report-dir` is set.
