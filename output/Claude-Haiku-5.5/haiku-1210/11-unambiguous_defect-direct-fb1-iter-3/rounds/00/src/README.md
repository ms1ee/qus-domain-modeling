# Data Processing and Automated Testing Platform

A standard-library-only Python 3.10 platform for common data processing
operations, automated unit testing, and local score feedback. It is driven
entirely from the command line.

## Environment Setup

- Python 3.10 or newer. No third-party packages are required.
- Run all commands from the project root directory.

## Module Description

`src/utils.py` exposes the data processing functions:

| Function | Description |
|----------|-------------|
| `compare_numbers(a, b)` | Returns -1, 0 or 1 for real numbers. |
| `filter_data(data, condition)` | Returns the items for which `condition` is true. |
| `create_adder(n)` | Returns a function that adds `n` to its argument. |
| `extract_unique(data)` | Returns unique elements in first-occurrence order. |
| `recursive_replace(data, target, replacement)` | Replaces `target` in nested lists, tuples and dict values. |
| `batch_map_replace(data, mapping)` | Applies an `old -> new` mapping to nested data in one pass. |

`src/scoring.py` discovers the tests in `tests/`, computes per-module pass
rates, and produces a total score (equal-weighted average of module scores).

`src/cli.py` is the command-line entry point.

## Testing Methods

Unit tests live in `tests/` and are named `test_<module>.py`. They cover
normal, abnormal and boundary cases.

## Command-Line Usage

```
python src/cli.py                                  # demo + tests + scoring
python src/cli.py --user-id E001 --name Alice all  # same, with identity
python src/cli.py run                              # demo only
python src/cli.py test                             # unit tests only
python src/cli.py score --output reports/s.json    # score report to file
```

When `--user-id` is given to `score` or `all`, the report is archived to
`reports/score_<user-id>.json` unless `--output` is specified.

The exit code of `all` and `test` is 0 when all tests pass and 1 otherwise.

## FAQ

**Why does `compare_numbers` raise an error for NaN?**
NaN has no ordering, so no meaningful -1/0/1 result exists.

**Are the input structures modified?**
No. `recursive_replace` and `batch_map_replace` return new structures.

**Why are dict keys not replaced?**
The specification replaces values only. Keys are kept as they are.

**The score shows 0 with no modules.**
Check that `tests/` exists and contains files named `test_*.py`.
