# Localized Data Processing and Automated Testing Platform

A standard-library-only Python 3.10 platform for common data processing
operations, automated unit testing, and local score feedback. It is driven
entirely from the command line, so it can be used in CI/CD or pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer (no third-party packages required).
- Run every command from the project root (the directory that contains `src/`
  and `tests/`).

```bash
python --version   # should print Python 3.10.x or newer
```

## 2. Project Layout

```
src/
  __init__.py      package marker
  __main__.py      enables `python -m src`
  cli.py           command-line interface
  core.py          platform metadata, user identity, execution records
  utils.py         data processing module (all operations)
  scoring.py       local scoring script (pass rates and scores)
  README.md        this document
tests/             unit tests (managed separately, one file per module)
```

## 3. Module Description

`utils.py` exposes the following functions:

| Function | Purpose |
|----------|---------|
| `compare_numbers(a, b)` | Returns `-1`, `0` or `1`. Rejects non-numbers and booleans; rejects NaN. |
| `filter_data(data, condition)` | Returns a new list with items for which `condition(item)` is truthy. |
| `create_adder(n)` | Returns a function `add(x)` that returns `x + n`. |
| `extract_unique(data)` | Returns unique elements in first-occurrence order (works for unhashable items). |
| `recursive_replace(data, target, replacement)` | Replaces every element equal to `target` at any nesting depth. Dict values are processed (keys are kept). Returns the same kind of structure. |
| `batch_map_replace(data, mapping)` | Replaces many elements in one pass using a dict `{old: new}`. Same structure rules as above. |

`core.py` provides `Platform`, `UserIdentity`, and `CommandExecution` records.

`scoring.py` runs the tests, groups results by module (`tests/test_<module>.py`
belongs to module `<module>`), and gives each module an equal share of 100 points.
A module's score is `pass_rate × (100 / number_of_modules)`.

## 4. Running Tests

Run the full unit test suite with the built-in runner:

```bash
python -m unittest discover -s tests -t tests -p "test_*.py" -v
```

Or use the platform command:

```bash
python -m src test
```

## 5. Command-Line Usage

```bash
python -m src                       # same as "all"
python -m src all                   # demo + unit tests + scoring
python -m src demo                  # run every operation with sample data
python -m src test                  # run unit tests only
python -m src score                 # run tests and print the score report
python -m src info                  # print platform information
```

Identity and archiving options (can be placed before or after the command):

```bash
python -m src --employee-id E1001 --name "Alice Zhang" score --output reports/alice.json
python -m src all --employee-id E1001 --name "Alice Zhang" --archive reports/executions.jsonl
```

- `--employee-id` and `--name` identify the submitter in reports and archives.
- `--output PATH` (`score`, `all`) saves the score report as JSON.
- `--archive PATH` appends a JSON-lines record of each execution.

### Exit Codes

| Code | Meaning |
|------|---------|
| `0` | Success (all tests passed / perfect score) |
| `1` | Some tests failed or the score is below 100 |
| `2` | Runtime error (e.g. missing `tests/` directory) |

## 6. Scoring Script Standalone

```bash
python src/scoring.py --employee-id E1001 --name "Alice Zhang" --output reports/score.json
```

## 7. FAQ

**Q: `ModuleNotFoundError: No module named 'utils'` appears when running tests.**
A: Run commands from the project root, and make sure `src/` is on `sys.path`
(the platform does this automatically; in custom scripts, insert the `src` directory).

**Q: The score is lower than 100 even though the code works.**
A: Check the per-module table. A module with failed or skipped tests loses its
share of points. Run `python -m src test` to see the failing test names.

**Q: Why is `True` rejected by `compare_numbers`?**
A: Booleans are technically integers in Python, but they are almost always a
data error in numeric comparisons, so they are rejected with `TypeError`.

**Q: Does `recursive_replace` change dictionary keys?**
A: No. Only dictionary values are processed. Keys are kept unchanged.

**Q: Are replacements in `batch_map_replace` applied repeatedly?**
A: No. The mapping is applied in a single pass, so a replacement value is never
mapped again.

**Q: Where are the execution records stored?**
A: Only when `--archive PATH` is given. Each run appends one JSON line with the
command line, timestamp (UTC), exit code, and submitter identity.
