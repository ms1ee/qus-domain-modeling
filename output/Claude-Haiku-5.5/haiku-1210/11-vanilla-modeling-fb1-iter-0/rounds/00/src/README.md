# Data Processing & Automated Testing Platform

A standard-library-only (Python 3.10+) platform for common data processing
operations, with automated unit tests and a local scoring script.

## 1. Environment Setup

- Python 3.10 or newer. No third-party packages are required.
- Run all commands from the project root directory (the folder containing `src/` and `tests/`).

## 2. Module Description

All processing functions live in `src/utils.py`:

| Function | Purpose |
|----------|---------|
| `compare_numbers(a, b)` | Returns -1 / 0 / 1 for numeric comparison. |
| `filter_data(data, condition)` | Returns a list of items for which `condition(item)` is true. |
| `create_adder(n)` | Returns a function `x -> x + n`. |
| `extract_unique(data)` | Returns unique items in first-occurrence order. |
| `recursive_replace(data, target, replacement)` | Replaces `target` in nested lists, tuples and dict values. Returns the same kind. |
| `batch_map_replace(data, mapping)` | Maps elements through a dict `mapping` in nested structures. Returns the same kind. |

Other files:

- `src/scoring.py` - runs each module's tests in `tests/test_<module>.py`, computes pass rates and scores (100 points total, equal weight per module), formats and archives reports.
- `src/cli.py` - command-line entry point.

## 3. Testing Methods

Each functional module has its own test file in `tests/` covering normal,
abnormal and boundary scenarios. Tests use the standard `unittest` framework.

## 4. Command-Line Usage

```bash
# Demo + tests + scoring in one command (default)
python -m src.cli

# Unit tests only (exit code 1 if any module fails)
python -m src.cli test

# Scoring report with identity marking
python -m src.cli score --employee-id E1001 --name "Alice Zhang"

# JSON output, archived to a custom directory
python -m src.cli score --employee-id E1001 --name "Alice Zhang" --format json --report-dir out/

# Score without archiving
python -m src.cli score --no-save

# Sample outputs of all functions
python -m src.cli demo
```

Reports are archived to `reports/` by default as
`score_<employeeId>_<timestamp>.txt` (or `.json`).

## 5. FAQ

**Q: Why does `python src/cli.py` work?**
The CLI adds the project root to `sys.path`, so both forms work. `python -m src.cli` is recommended.

**Q: A module shows "test file missing".**
Ensure `tests/test_<module>.py` exists (for example `tests/test_batch_mapper.py`).

**Q: What does the exit code mean?**
`0` means all tests passed and the score is full; non-zero means at least one failure, so the command is suitable for CI gates.

**Q: How is the score computed?**
Each of the six modules is worth 100/6 points. A module's score is its pass rate multiplied by its weight.
