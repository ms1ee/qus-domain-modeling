# Localized Data Processing and Automated Testing Platform

A standard-library-only Python 3.10 toolkit for common data processing
operations, with automated unit tests and a local scoring script.
Everything runs from the command line, so it can be plugged into CI/CD
or data pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

```bash
python --version   # should print Python 3.10.x or newer
```

## 2. Project Layout

```
src/
  utils.py     Data processing module (all functions)
  score.py     Local scoring script (runs tests, computes pass rates)
  main.py      Command-line entry point (demo, tests, identity archiving)
  README.md    This document
tests/         Unit tests (one file per module, e.g. test_utils.py)
reports/       Archived score reports (created automatically)
```

## 3. Module Description

`utils` provides the following functions:

| Function | Returns | Description |
|---|---|---|
| `compare_numbers(a, b)` | `-1 / 0 / 1` | Numeric comparison for sorting and threshold checks. Raises `TypeError` for non-numbers and `ValueError` for NaN. |
| `filter_data(data, condition)` | `list` | Keeps items for which `condition(item)` is true. The input is not modified. |
| `create_adder(n)` | `callable(x)` | Returns a function that adds `n` to its argument. |
| `extract_unique(data)` | `list` | Elements that occur exactly once, in original order. |
| `recursive_replace(data, target, replacement)` | same kind as `data` | Replaces `target` in nested lists, tuples and dict values. |
| `batch_map_replace(data, mapping)` | same kind as `data` | Replaces many elements at once using a `{old: new}` dictionary, recursively. |

All functions return new objects and never mutate their inputs.

## 4. Testing Methods

Run the whole unit test suite with the standard library:

```bash
python -m unittest discover -s tests -t tests
```

Each functional module has its own test file (for example
`tests/test_utils.py`) covering normal, abnormal and boundary cases.

## 5. Command-Line Usage

Run everything (demo, tests and scoring) with one command:

```bash
python src/main.py --user-id E1001 --name "Alice" --command all
```

Options:

| Option | Description |
|---|---|
| `--user-id` / `--employee-id` | Identity used in the archived report file name. Defaults to `anonymous`. |
| `--name` | Name of the submitter, stored in the archive. |
| `--command` | `all` (default), `demo` (examples only) or `test` (tests and score only). |
| `--report-dir` | Directory for archived reports. Defaults to `reports/`. |

Run only the local score script:

```bash
python src/score.py
python src/score.py --json reports/my_score.json
```

The exit code is `0` when every test passes and `1` otherwise, which makes
the commands suitable for CI pipelines.

## 6. FAQ

**Q: Why does `filter_data` keep the items that match the condition?**
A: The condition describes the items to retain. To drop matching items
(for example, when cleaning logs), negate the condition:
`filter_data(logs, lambda line: not is_noise(line))`.

**Q: Does `extract_unique` treat `1`, `1.0` and `True` as the same value?**
A: Hashable values follow Python equality, so `1`, `1.0` and `True` are the
same key. Use a separate type check if that distinction matters.

**Q: Why does `compare_numbers` reject strings?**
A: The function is meant for numeric business values. Convert inputs with
`int()` or `float()` before calling it.

**Q: Which parts of a dict are processed by `recursive_replace` and `batch_map_replace`?**
A: Only the values. Keys are left unchanged.

**Q: The score is lower than 100. What now?**
A: Run `python src/score.py` and read the `FAILED:` lines, which list the
failing test IDs for each module.

**Q: Where are reports stored?**
A: Each `--command all` or `--command test` run writes a JSON file to
`reports/` named after the user ID and timestamp.
