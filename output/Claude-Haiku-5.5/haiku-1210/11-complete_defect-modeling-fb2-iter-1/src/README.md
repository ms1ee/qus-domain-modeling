# Localized Data Processing and Automated Testing Platform

A standard-library-only Python 3.10 platform for common data processing
operations, with automated unit tests and local score feedback. It is driven
entirely from the command line, so it can be used in CI/CD or pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

```bash
python --version   # must be 3.10+
cd <project-root>  # the directory that contains src/ and tests/
```

## 2. Project Layout

```
src/
  __init__.py     package marker
  __main__.py     entry point for `python -m src`
  cli.py          command-line interface
  scoring.py      local scoring (runs tests, computes module and total scores)
  utils.py        data processing functions
  README.md       this document
tests/            unit tests (test_<module>.py), one file per module
submissions/      archived submissions (created automatically)
```

## 3. Module Description

`src/utils.py` provides:

| Function | Description |
|----------|-------------|
| `compare_numbers(a, b)` | Returns -1, 0 or 1. Rejects non-numbers and booleans (TypeError), NaN (ValueError). |
| `filter_data(data, condition) -> list` | Keeps items for which `condition(item)` is truthy. |
| `create_adder(n) -> callable(x)` | Returns a function that adds `n` to its argument. |
| `extract_unique(data) -> list` | Removes duplicates, keeping the first occurrence and original order. Works with unhashable items too. |
| `recursive_replace(data, target, replacement)` | Replaces `target` anywhere in nested lists, tuples and dict values. Returns the same kind of structure. |
| `batch_map_replace(data, mapping)` | Maps each value found in `data` through `mapping` (a dict), recursively. Returns the same kind of structure. |

Equality in `recursive_replace` and keys in `batch_map_replace` follow Python's
`==` semantics (for example, `1 == True`).

## 4. Testing

Each module has its own test file in `tests/` named `test_<module>.py`
(for example `tests/test_utils.py`). Tests cover normal, abnormal and boundary
cases. Run them with:

```bash
python -m src test
```

## 5. Local Scoring

Scoring runs every `tests/test_*.py` file as one module:

- `passRate` = passed tests / total tests
- `score` = passRate × 100 (per module)
- `totalScore` = mean of the module scores (0–100)

A test file that fails to import counts as one failed test.

```bash
python -m src score
python -m src --format json score
```

## 6. Command-Line Usage

General form:

```bash
python -m src [--employee-id ID] [--name NAME] [--archive-dir DIR] [--format text|json] COMMAND
```

| Command | Purpose |
|---------|---------|
| `demo`  | Runs every processing function on sample data and prints the results. |
| `test`  | Runs all unit tests. Exit code 0 on success, 1 otherwise. |
| `score` | Computes local scores, prints them and archives the submission. |
| `all`   | Runs `demo`, `test` and `score` in one go. |

Options must be placed before the command name. Examples:

```bash
python -m src all
python -m src --employee-id E1024 --name "Alice Zhang" score
python -m src --employee-id E1024 --archive-dir ./my_archive all
```

Each `score` or `all` run creates a folder under `submissions/` (or the
`--archive-dir` directory) named `<timestamp>_<employeeId or name or anonymous>`,
containing:

- `submission.json`: submission time, command, user identity, archive path and full score report
- `score_report.txt`: human-readable score table

## 7. FAQ

**Q: Why does `python -m src test` say no tests directory was found?**
Create a `tests/` directory in the project root with `test_<module>.py` files.

**Q: Why is my module score 0?**
Either it has no tests, or its test file cannot be imported (syntax or import
error). Run `python -m src test` to see the details.

**Q: Can I use the platform without an identity?**
Yes. Submissions without `--employee-id` or `--name` are archived as `anonymous`.

**Q: Does `--format json` change the archive?**
No. Archives always contain `submission.json` and `score_report.txt`. The
`--format` option only affects what is printed to the console.

**Q: How do I integrate with CI?**
Use the exit code of `python -m src test` or `python -m src all`. It is 0 when
all tests pass and 1 otherwise.
