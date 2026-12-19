# Data Processing and Automated Testing Platform

A localized, command-line platform for common data processing operations and
automated verification. Standard library only (Python 3.10+).

## 1. Environment Setup

- Python 3.10 or newer. No third-party packages are required.
- Recommended layout:

```
project/
├── src/          # source code (this directory)
│   ├── README.md
│   ├── main.py
│   ├── scoring.py
│   └── utils.py
├── tests/        # unit tests (managed in one place)
└── reports/      # generated score reports (created automatically)
```

Check your interpreter with `python --version`.

## 2. Module Description

### `utils.py`

| Function | Description |
|----------|-------------|
| `compare_numbers(a, b)` | Returns `-1`, `0`, or `1`. Raises `TypeError` for non-numeric input, `ValueError` for NaN. |
| `filter_data(data, condition) -> list` | Keeps items for which `condition(item)` is truthy. |
| `create_adder(n) -> callable(x)` | Returns a function that adds `n` to `x`. |
| `extract_unique(data) -> list` | Removes duplicates while keeping first-occurrence order. Works with unhashable items. |
| `recursive_replace(data, target, replacement)` | Replaces `target` throughout nested lists, tuples, and dict values. Returns the same kind of structure. |
| `batch_map_replace(data, mapping)` | Replaces each element found in `mapping` (single pass, no chaining). Same recursion and return rules as above. |

Notes:
- Booleans are rejected by the numeric functions.
- Dict keys are never modified; only values are processed.

### `scoring.py`

Discovers and runs all tests in `tests/`, computes a pass rate for each test
module, and reports a total score out of 100. Reports can be archived as JSON.

### `main.py`

Single entry point for demos, tests, and scoring.

## 3. Testing Methods

Run every unit test from the project root:

```
python -m unittest discover -s tests -v
```

Or run the local scorer, which prints per-module scores:

```
python src/main.py score
```

## 4. Command-Line Usage

```
python src/main.py [--user-id ID] [--name NAME] [command] [options]
```

| Command | Purpose |
|---------|---------|
| (none) / `all` | Run demo, tests, and scoring. |
| `demo` | Print examples of every function. |
| `test` | Run the unit tests with detailed output. |
| `score [--output PATH]` | Run tests, print the score report, and save JSON. |

Examples:

```
python src/main.py
python src/main.py --user-id E1001 --name "Alice" score
python src/main.py score --output reports/alice.json --user-id E1001
```

Exit codes: `0` when all tests pass, `1` otherwise. This makes the program
suitable for CI/CD pipelines.

## 5. FAQ

**Q: Why does `import utils` fail?**
Run the scripts through `src/main.py`, which adds `src/` to the import path
automatically. If you import the modules from your own script, add `src/` to
`sys.path` first.

**Q: Where are reports saved?**
By default in `reports/` at the project root, with the user ID and a timestamp
in the file name. Use `--output` to choose a path.

**Q: My score is below 100. What now?**
Run `python src/main.py test` to see which tests fail and why.

**Q: Does `--user-id` affect the tests?**
No. It only labels the printed output and the archived report.

**Q: Can I use Python older than 3.10?**
Not guaranteed. The code is written for Python 3.10 and newer.
