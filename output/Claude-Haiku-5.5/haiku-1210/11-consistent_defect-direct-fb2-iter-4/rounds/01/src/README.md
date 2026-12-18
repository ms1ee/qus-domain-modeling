# Data Processing and Automated Testing Platform

A local, standard-library-only Python platform for common data processing
operations, automated unit testing, and local score feedback. It is driven
entirely from the command line, so it can be integrated into CI/CD or data
pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

```bash
python --version   # should print Python 3.10+
```

Run all commands from the project root (the directory that contains `src/`
and `tests/`).

## 2. Project Layout

```
src/
  __init__.py     package metadata
  __main__.py     enables `python -m src`
  utils.py        data processing functions
  scoring.py      per-module test statistics and score reports
  cli.py          command-line interface
  README.md       this document
tests/            unit tests (one file per module: test_<module>.py)
```

## 3. Module Description

`src/utils.py` provides the following functions:

| Function | Description |
| --- | --- |
| `compare_numbers(a, b)` | Returns `-1`, `0` or `1`. Raises `TypeError` for non-numeric input and `ValueError` for NaN. |
| `filter_data(data, condition)` | Returns a new list with items for which `condition(item)` is true. |
| `create_adder(n)` | Returns a function `add(x)` that returns `x + n`. |
| `extract_unique(data)` | Returns the distinct elements in original order, keeping the first occurrence of each. |
| `recursive_replace(data, target, replacement)` | Replaces `target` in nested lists, tuples and dict values. Returns the same kind of structure. |
| `batch_map_replace(data, mapping)` | Applies a `{old: new}` mapping to every element, including nested ones, in a single pass. |

Inputs are never modified; new structures are returned.

`src/scoring.py` runs every `tests/test_*.py` file as a separate module,
computes passed/total counts, per-module scores and an overall score
(percentage of passed tests), and can archive the report as JSON.

## 4. Testing Methods

Run every unit test:

```bash
python -m src test
```

Test files are grouped by module and cover normal, abnormal and boundary
cases. The `tests/` directory is the single location for all test files.

## 5. Command-Line Usage

```bash
python -m src run                                  # run all functions on sample data
python -m src test                                 # run all unit tests (verbose)
python -m src score                                # print local score report
python -m src all                                  # demo + tests + score
```

Identity marking and archiving:

```bash
python -m src --user-id E1024 --name "Alice" score
python -m src --user-id E1024 --name "Alice" all --archive-dir reports/
```

- `--user-id` records an employee ID or other identifier.
- `--name` records the participant name.
- `--archive-dir` writes a timestamped JSON report to the given directory.

Exit codes: `0` on success, `1` when tests fail (for `test` and `all`),
`2` for invalid usage.

## 6. FAQ

**Q: Why does `python -m src` fail with `No module named src`?**
Run the command from the project root, not from inside `src/`.

**Q: Why does `filter_data` keep items for which the condition is true?**
The primary specification states that matching items are retained. To drop
matching items, pass a negated condition, e.g. `lambda x: not is_bad(x)`
becomes `lambda x: is_bad(x)` inverted accordingly.

**Q: What counts as a passed test?**
A test passes when it runs without failure, error or skip. Skipped tests
are not counted as passed.

**Q: Does the scorer need network access or extra packages?**
No. It uses only `unittest` and the standard library.

**Q: Where are reports saved?**
Only when `--archive-dir` is given. Otherwise the report is printed to stdout.

**Q: Can `recursive_replace` match a list or dict as the target?**
Replacement applies to scalar leaves. Containers are traversed, so a
container is not matched as a whole.
