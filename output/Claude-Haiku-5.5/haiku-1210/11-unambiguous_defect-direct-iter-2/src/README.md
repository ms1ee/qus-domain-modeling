# Data Processing and Automated Testing Platform

A localized, standard-library-only Python 3.10 platform for common data processing
operations, automated unit testing, and local score feedback. It is driven entirely
from the command line, so it can be integrated into CI/CD or data pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

Project layout:

```
project-root/
├── src/          # source code (utils, scoring, cli)
└── tests/        # unit tests (test_<module>.py)
```

## 2. Module Description

`src/utils.py` provides the data processing functions:

| Function | Description |
|----------|-------------|
| `compare_numbers(a, b)` | Returns -1, 0 or 1. Raises `TypeError` for non-numeric input and `ValueError` for NaN. |
| `filter_data(data, condition)` | Returns a list of items for which `condition(item)` is truthy. |
| `create_adder(n)` | Returns a function `add(x)` that returns `x + n`. |
| `extract_unique(data)` | Returns unique elements in first-occurrence order. |
| `recursive_replace(data, target, replacement)` | Replaces `target` at any depth in lists, tuples and dict values. Returns the same kind. |
| `batch_map_replace(data, mapping)` | Replaces many elements at once using `mapping`. A tuple key `(a, b, c)` forms an element group sharing one replacement value. Returns the same kind. |

`src/scoring.py` runs the tests in `tests/`, computes per-module pass rates and a total score.

`src/cli.py` is the command-line entry point.

## 3. Testing Methods

Run all unit tests with verbose output:

```
python src/cli.py test
```

Tests cover normal, abnormal and boundary scenarios for each module.

## 4. Command-Line Usage

Run from the project root. Options `--employee-id`, `--name` and `--output` are accepted by every command.

| Command | Purpose |
|---------|---------|
| `python src/cli.py demo` | Show example outputs of all functions. |
| `python src/cli.py test` | Run all unit tests. Exit code 0 means all passed. |
| `python src/cli.py score` | Run tests and print per-module pass rates and total score. |
| `python src/cli.py all` | Run demo, then scoring. |

Identity and archiving example:

```
python src/cli.py score --employee-id E1024 --name "Alice" --output reports/score_E1024.json
```

The `python -m src <command>` form is also supported from the project root.

## 5. Scoring

- Each `tests/test_<module>.py` file is one scored module.
- Module score = passed tests / total tests × 100 (skipped tests count as not passed).
- Total score = mean of module scores, from 0 to 100.

## 6. FAQ

**Q: Why does `python src/cli.py test` fail to import `utils`?**
A: The CLI and scoring code add `src/` to `sys.path` automatically. Make sure you run the command from the project root or give the correct path.

**Q: What does the `--output` option produce?**
A: A JSON file containing the identity, timestamp, per-module statistics, failed test IDs and total score.

**Q: How is a tuple key handled in `batch_map_replace`?**
A: `{("dog", "wolf"): "canine"}` maps both `"dog"` and `"wolf"` to `"canine"`. Tuple keys are therefore always treated as groups.

**Q: `compare_numbers` rejects `True`. Why?**
A: Booleans are numerically valid in Python but are almost always a data error in numeric comparisons, so they are rejected with `TypeError`.

**Q: The exit code is non-zero. What now?**
A: Run `python src/cli.py test` to see failing tests in verbose output. The `score` command also lists failed test IDs per module.
