# Localized Data Processing & Automated Testing Platform

## 1. Environment Setup

- Python 3.10 or newer.
- Standard library only; no packages need to be installed.

## 2. Project Layout

```
src/
  utils.py      Data processing functions
  scoring.py    Test discovery, pass-rate calculation, score report
  main.py       Command-line entry point
  README.md     This guide
tests/          Unit tests (test_*.py), one file per module
results/        Archived JSON score reports (created automatically)
```

## 3. Module Description

| Function | Description |
|----------|-------------|
| `compare_numbers(a, b)` | Returns -1, 0 or 1 for a < b, a == b, a > b. |
| `filter_data(data, condition)` | Returns a list of items for which `condition(item)` is true, keeping order. |
| `create_adder(n)` | Returns a function `x -> x + n`. |
| `extract_unique(data)` | Returns elements occurring exactly once, keeping original order. |
| `recursive_replace(data, target, replacement)` | Replaces `target` in nested lists, tuples and dict values; returns the same kind. |
| `batch_map_replace(data, mapping)` | Replaces values found in `mapping` (old -> new) across nested structures; returns the same kind. |

## 4. Testing Methods

Run the full test suite and score report with one command:

```
python src/main.py run --user-id E1001 --name "Alice"
```

The report lists each module's total, passed and failed tests, the module
score (pass rate x 100) and the total score. Reports are archived to
`results/` as JSON unless `--no-save` is given. The exit code is `0` when all
tests pass and `1` otherwise, which makes the command suitable for CI.

## 5. Command-Line Usage

| Command | Purpose |
|---------|---------|
| `python src/main.py` | Same as `run`. |
| `python src/main.py run [--user-id ID] [--name NAME] [--no-save]` | Run tests and produce the score report. |
| `python src/main.py demo` | Show examples of every function. |
| `python src/main.py compare A B` | Print the result of `compare_numbers`. |
| `python src/main.py unique V1 V2 ...` | Print values occurring exactly once. |
| `python src/main.py add N X` | Print `X + N`. |

Identity options (`--user-id`, `--name`) can be given before or after the
subcommand and are stored in the archived report.

## 6. FAQ

**Q: Why does `filter_data` keep items that match the condition?**
The function returns the items for which the condition is true. To drop
matching items instead, pass a negated condition, e.g. `lambda x: not is_bad(x)`
is kept; `lambda x: is_bad(x)` yields the bad items.

**Q: `compare_numbers` raised TypeError.**
Only real numbers (int, float, Fraction, Decimal-compatible reals) are accepted.
Booleans and strings are rejected.

**Q: Where are the reports stored?**
In the `results/` directory at the project root, named
`report_<user-id>_<timestamp>.json`.

**Q: Test discovery finds no modules.**
Make sure the test files live in `tests/` and are named `test_*.py`.
