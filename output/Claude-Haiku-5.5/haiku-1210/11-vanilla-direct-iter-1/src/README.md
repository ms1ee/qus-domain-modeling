# Data Processing & Automated Testing Platform

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required (standard library only).

```bash
python --version
```

## 2. Module Description

| Module | Path | Description |
|---|---|---|
| utils | `src/utils.py` | Data processing functions |
| scoring | `src/scoring.py` | Runs tests per module, computes pass rates and total score |
| cli | `src/cli.py` | Command-line entry point |

Functions in `src/utils.py`:

- `compare_numbers(a, b)` – returns -1 / 0 / 1.
- `filter_data(data, condition)` – keeps items for which `condition(item)` is true.
- `create_adder(n)` – returns a function `x -> x + n`.
- `extract_unique(data)` – unique items in first-occurrence order.
- `recursive_replace(data, target, replacement)` – replaces `target` in nested lists, tuples, dicts (values) and single values.
- `batch_map_replace(data, mapping)` – replaces each element found as a key in `mapping` with its value.

## 3. Testing Methods

All unit tests live in the `tests/` directory (normal, abnormal and boundary cases).

```bash
python -m src.cli test
```

## 4. Command-Line Usage

```bash
# Run demo, tests and scoring in one go, with identity marking
python -m src.cli all --id E001 --name "Alice"

# Only run the demonstration
python -m src.cli demo

# Only run the unit tests
python -m src.cli test

# Run tests and produce a score report (archived to reports/ as JSON)
python -m src.cli score --id E001 --name "Alice"

# Score without archiving
python -m src.cli score --no-save
```

Exit code is `0` when all tests pass, `1` otherwise (for CI integration).

## 5. Score Report

Each test module's pass rate becomes its score (0–100). The total score is the average of module scores. Reports are saved to `reports/<id>_<name>_<timestamp>.json`.

## 6. FAQ

**Q: Why does `score` show a load error for a module?**
A: The test file failed to import or discover. Check the file name (`test_<module>.py`) and syntax.

**Q: Can I run the scripts from another directory?**
A: Yes. The scripts add the project root to `sys.path` automatically, but running `python -m src.cli` from the project root is recommended.

**Q: Are third-party packages needed?**
A: No.
