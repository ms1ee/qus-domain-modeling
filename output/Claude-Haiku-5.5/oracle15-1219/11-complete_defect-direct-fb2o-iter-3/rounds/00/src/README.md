# Data Processing and Automated Testing Platform

A local, standard-library-only Python platform for common data processing
operations, with automated unit tests and local score feedback. It is fully
command-line driven and suitable for CI/CD or data pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

```bash
python --version   # should print Python 3.10.x or newer
```

## 2. Project Layout

```
src/
  utils.py      # data processing functions
  scoring.py    # test execution, pass rate and score calculation
  main.py       # command-line entry point
  README.md     # this document
tests/          # unit tests (test_<module>.py), managed here
reports/        # optional archive directory for score JSON files
```

## 3. Module Description

| Function | Description |
|----------|-------------|
| `compare_numbers(a, b)` | Returns -1, 0 or 1 comparing two real numbers. Raises `TypeError` for non-numbers and `ValueError` for NaN. |
| `filter_data(data, condition) -> list` | Returns items for which `condition(item)` is truthy. |
| `create_adder(n) -> callable(x)` | Returns a function that adds `n` to its argument. |
| `extract_unique(data) -> list` | Returns unique elements in first-occurrence order. Works with unhashable items. |
| `recursive_replace(data, target, replacement)` | Replaces `target` throughout nested lists, tuples and dict values. Returns the same kind of structure. |
| `batch_map_replace(data, mapping)` | Replaces each leaf value found as a key of `mapping` with its mapped value. Returns the same kind of structure. |

Import path: `from utils import ...` (the `src/` directory must be on `sys.path`).

## 4. Testing Methods

Unit tests live in `tests/` and cover normal, abnormal and boundary cases.

- Run all tests:
  ```bash
  python src/main.py test
  ```
- Run a single test file with unittest:
  ```bash
  python -m unittest discover -s tests -p "test_utils.py"
  ```

## 5. Command-Line Usage

```bash
python src/main.py                 # same as "all"
python src/main.py demo            # run examples of every function
python src/main.py test            # run all unit tests
python src/main.py score           # module pass rates and total score
python src/main.py all --user-id E001 --name "Alice" --json reports/E001.json
```

Options:

- `--user-id`: employee ID or other identifier for the submitter.
- `--name`: submitter name.
- `--json PATH`: archive the score report as JSON (for `score` and `all`).

Exit code is `0` when everything passes and `1` otherwise, so the commands can
be used directly in CI pipelines.

## 6. Scoring

- Each `tests/test_<name>.py` file is one module.
- Module score = passed tests / total tests x 100.
- Total score = average of module scores.

## 7. FAQ

**Q: Why does `import utils` fail?**
Run the program through `python src/main.py`, or add `src/` to `PYTHONPATH`.

**Q: A test module shows an error instead of a score.**
The test file likely failed to import. Run `python src/main.py test` to see
the traceback.

**Q: `compare_numbers` raises `ValueError`.**
NaN values have no ordering and are rejected explicitly.

**Q: Does `batch_map_replace` modify my input?**
No. All functions return new containers and leave the input unchanged.

**Q: Which Python version is required?**
Python 3.10 or newer.
