# Data Processing and Automated Testing Platform

A local, standard-library-only Python 3.10 platform for common data processing
operations, with automated unit tests and local scoring.

## Environment Setup

- Python 3.10 or newer. No third-party packages are required.
- Run all commands from the project root directory.

## Module Description

`src/utils` (imported as `utils`) provides:

| Function | Description |
| --- | --- |
| `compare_numbers(a, b)` | Returns -1, 0 or 1 for numeric comparison. Raises `TypeError` for non-numbers. |
| `filter_data(data, condition) -> list` | Keeps items for which `condition(item)` is truthy. |
| `create_adder(n) -> callable(x)` | Returns a function that adds `n` to `x`. |
| `extract_unique(data) -> list` | Removes duplicates while preserving first-occurrence order. |
| `recursive_replace(data, target, replacement)` | Replaces `target` in nested lists, tuples and dict values. |
| `batch_map_replace(data, mapping)` | Replaces each element found as a key in `mapping` with its value. |

`src/main.py` is the command-line entry point. `src/scoring.py` is the local
scoring script.

## Testing Methods

Unit tests live in the `tests/` directory, one module per functional module
(e.g. `tests/test_compare_numbers.py`).

```
python -m unittest discover -s tests -t .
```

## Command-Line Usage

Run everything (demo, tests and scoring) in one command:

```
python src/main.py --user-id E1001 --name Alice
```

Options:

- `--user-id`: employee ID or user identifier (default `anonymous`).
- `--name`: submitter name (default `unknown`).
- `--demo-only`: only run function demonstrations.
- `--tests-only`: only run unit tests; exit code is non-zero on failure.
- `--score-only`: only run scoring; prints a per-module report and total score
  (out of 100) and archives the JSON result to `results/`.

## FAQ

**Q: Why does the score script report "test module missing"?**
The corresponding test file under `tests/` does not exist or cannot be imported.

**Q: Where are results stored?**
In the `results/` directory at the project root, as JSON files named
`score_<user-id>_<timestamp>.json`.

**Q: Can I use the utilities from another script?**
Yes. Add `src/` to `sys.path` and use `from utils import ...`.
