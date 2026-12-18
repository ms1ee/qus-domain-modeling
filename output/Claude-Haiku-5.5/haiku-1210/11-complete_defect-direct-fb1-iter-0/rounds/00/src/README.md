# Data Processing & Automated Testing Platform

A standard-library-only Python 3.10 platform for common data processing operations
with automated tests and local scoring. No GUI; everything runs from the command line.

## Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

Run all commands from the project root (the directory containing `src/` and `tests/`).

## Module Description

Package `src/utils` provides:

- `compare_numbers(a, b)`: returns -1, 0 or 1; raises `TypeError` for non-numbers.
- `filter_data(data, condition) -> list`: keeps items where `condition(item)` is truthy.
- `create_adder(n) -> callable(x)`: returns a function adding `n` to `x`.
- `extract_unique(data) -> list`: removes duplicates, keeping first occurrences and order.
- `recursive_replace(data, target, replacement)`: replaces `target` in nested lists and
  dict values; returns the same kind of structure.
- `batch_map_replace(data, mapping)`: applies a `{old: new}` mapping in one pass.
  A key may be a group (list, tuple, set or frozenset) whose members all map to the value.

## Testing Methods

Unit tests live in `tests/` (one `test_<module>.py` per module) and use `unittest`:

```
python -m unittest discover -s tests -t tests
```

## Command-Line Usage

Run everything (demo + tests):

```
python -m src
```

Identify the submitter and print the score report:

```
python -m src --employee-id E1001 --name "Alice" --score
```

Save the score report as JSON:

```
python -m src --employee-id E1001 --name "Alice" --report reports/score.json
```

Other options: `--skip-demo`, `--skip-tests`, `-v/--verbose`.

Exit code is `0` when all tests pass and `1` otherwise, suitable for CI pipelines.

Score-only script:

```
python -m src.scoring
```

## FAQ

**Q: Why does `compare_numbers` reject strings?**
It only accepts real numbers (booleans excluded) to avoid silent mis-comparisons.

**Q: Does `recursive_replace` change the input?**
No. It returns new lists and dicts; the input is left untouched.

**Q: How are dict keys handled?**
Keys are never replaced; only values are processed.

**Q: How is the total score calculated?**
Each test module has equal weight; its score is its pass rate times 100, and the total is the average.

**Q: Tests cannot be found.**
Make sure you run commands from the project root and that `tests/` exists.
