# Data Processing & Automated Testing Platform

A standard-library-only Python 3.10 platform for common data processing
operations, with automated tests and a local scoring tool. Everything is
driven from the command line.

## Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

```bash
python --version   # must be 3.10+
```

## Project Layout

```
src/
  utils.py      # data processing functions
  scoring.py    # test discovery, per-module pass rates, reports
  main.py       # command-line entry point
  README.md     # this document
tests/          # unit tests (normal, abnormal, boundary cases)
```

## Modules

| Function | Description |
|---|---|
| `compare_numbers(a, b)` | Returns -1/0/1 for numeric comparison. |
| `filter_data(data, condition)` | Keeps items for which `condition(item)` is true. |
| `create_adder(n)` | Returns a function `x -> x + n`. |
| `extract_unique(data)` | Removes duplicates, keeping first-occurrence order. |
| `recursive_replace(data, target, replacement)` | Replaces `target` in nested lists/dicts. |
| `batch_map_replace(data, mapping)` | Maps elements through a `{old: new}` dict, including nested data. |

## Testing

Run all tests from the project root:

```bash
python src/main.py test
```

Tests are discovered automatically from the `tests/` directory.

## Scoring

Generate a per-module score report and total score:

```bash
python src/main.py score --user-id 10086 --name "Alice"
python src/main.py score --user-id 10086 --name "Alice" --output reports/alice.json
```

## Command-Line Usage

```bash
python src/main.py                      # run demo + tests + score (one click)
python src/main.py demo                 # show examples of every function
python src/main.py test                 # run unit tests (verbose)
python src/main.py score                # compute local score report
python src/main.py all --user-id 1001 --name "Bob" --output reports/bob.json
```

Exit status is `0` when all tests pass, and `1` otherwise.

## FAQ

**Q: The tests cannot find `utils`.**
A: Run the commands from the project root using `python src/main.py ...`.
The entry point adds `src/` to the import path automatically.

**Q: Why does `recursive_replace` not replace `1` inside values equal to `True`?**
A: Replacement requires matching types as well as values, so `True` and `1`
are treated as different values.

**Q: Does the input data change?**
A: No. All functions return new lists or dicts and leave the input untouched.

**Q: How is the total score calculated?**
A: Total score is the percentage of passed tests across all modules. Each
module's score is its own pass rate.
