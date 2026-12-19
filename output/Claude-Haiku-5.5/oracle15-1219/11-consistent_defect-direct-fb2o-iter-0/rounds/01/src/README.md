# Data Processing and Automated Testing Platform

A localized, standard-library-only Python 3.10 platform for common data
processing operations, automated unit testing, and local score feedback.
All functionality is exposed through the command line.

## Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

## Project Layout

```
src/
  utils.py      data processing functions
  scoring.py    test discovery, pass-rate statistics, report output
  cli.py        command-line entry point
  README.md     this document
tests/          unit tests (one test_<module>.py per module)
```

## Module Description

| Function | Description |
|----------|-------------|
| `compare_numbers(a, b)` | Returns -1, 0 or 1. Raises `TypeError` for non-numbers, `ValueError` for NaN. |
| `filter_data(data, condition)` | Returns a new list keeping items for which `condition(item)` is true. |
| `create_adder(n)` | Returns a function `x -> x + n`. |
| `extract_unique(data)` | Returns elements that occur exactly once, in original order. |
| `recursive_replace(data, target, replacement)` | Replaces `target` in nested lists, tuples and dict values. Returns the same kind of structure. Dict keys are preserved. |
| `batch_map_replace(data, mapping)` | Applies a `{old: new}` mapping to all elements (recursively) in a single pass. Returns the same kind of structure. |

## Testing Methods

Run the unit tests and see the score report:

```
python src/cli.py test
```

Tests are discovered from `tests/` and grouped by module. Each module's
score is its pass rate (passed / total * 100). The total score is the
average of module scores.

## Command-Line Usage

```
python src/cli.py                       # demo + tests (default "all")
python src/cli.py run                   # demonstration only
python src/cli.py test                  # tests and score only
python src/cli.py test --user-id E1001 --name "Alice"
python src/cli.py all --user-id E1001 --name "Alice" --report reports/score.json
```

Options:

- `--user-id`  employee ID or other identifier, printed in the report.
- `--name`     user name, printed in the report.
- `--report`   path where the JSON score report is archived.

Exit code is `0` when every test passes and `1` otherwise, so the command
can be used directly in CI/CD pipelines.

## FAQ

**Q: `filter_data` keeps or drops matching items?**
A: It keeps the items for which the condition returns a truthy value. To drop
matching items, negate the condition, e.g. `filter_data(data, lambda x: not is_bad(x))`.

**Q: Why does `recursive_replace` not replace a list target?**
A: Lists, tuples and dicts are always traversed as containers, so only leaf
values can be matched.

**Q: Why is the total score not 100 even though most tests pass?**
A: The total is the average of module scores, so each module has equal
weight. Check the per-module table for the failing module.

**Q: The report says "tests directory not found".**
A: Run the command from any location; the script locates `tests/` relative to
the project root (the parent of `src/`). Make sure that directory exists.

**Q: Which Python version is required?**
A: Python 3.10 or newer, standard library only.
