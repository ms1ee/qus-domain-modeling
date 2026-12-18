# Data Processing and Automated Testing Platform

A standard-library-only Python 3.10 platform for common data processing
operations, with automated tests and local scoring. Everything runs from the
command line, so it integrates easily with CI/CD or data pipelines.

## Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

## Project Layout

```
project/
├── src/
│   ├── utils.py     # Data processing functions
│   ├── scorer.py    # Test runner and score calculator
│   ├── main.py      # Command-line entry point
│   └── README.md    # This document
├── tests/           # Unit tests (test_*.py)
└── results/         # Archived score reports (created automatically)
```

## Modules

`utils` provides:

- `compare_numbers(a, b)`: returns -1, 0 or 1 for real numbers; raises
  `TypeError` for non-numbers and `ValueError` for NaN.
- `filter_data(data, condition)`: returns a list of items for which
  `condition(item)` is truthy.
- `create_adder(n)`: returns a function `x -> x + n`.
- `extract_unique(data)`: returns unique elements in first-occurrence order
  (supports unhashable elements).
- `recursive_replace(data, target, replacement)`: replaces `target` throughout
  nested lists, tuples and dict values; returns the same container kind.
- `batch_map_replace(data, mapping)`: applies a dict mapping in one pass. Keys
  may be single values or tuple/frozenset groups whose members all map to the
  same value.

## Testing

Run all unit tests:

```
python -m unittest discover -s tests -t tests -v
```

Or through the platform:

```
python src/main.py test
```

## Command-Line Usage

```
python src/main.py                       # demo + score + archive (default "all")
python src/main.py demo                  # print example outputs
python src/main.py test                  # run unit tests
python src/main.py score                 # per-module pass rates and total score
python src/main.py all --user-id E1001 --name "Alice"
```

The `all` command archives the report as JSON in `results/` with the submitted
user ID and name. The exit code is `0` when every test passes and `1`
otherwise, which makes it suitable for CI pipelines.

## Scoring

Each `tests/test_*.py` file is treated as a module. Its score is the percentage
of passed tests (skipped and failed tests count as not passed). The total score
is the average of the module scores, out of 100.

## FAQ

**Q: Why does `score` report a module with 0 tests?**
A: The module file was found but no test cases were loaded. Check that test
classes inherit from `unittest.TestCase` and that method names start with `test`.

**Q: Imports fail when running tests.**
A: Make sure you run commands from the project root. `scorer.py` and `main.py`
add `src/` to `sys.path` automatically, so tests can use `from utils import ...`.

**Q: Where are the results stored?**
A: In the `results/` directory at the project root, one JSON file per run.

**Q: The user ID contains special characters. Is that a problem?**
A: The archive filename replaces unsafe characters with underscores; the JSON
content keeps the original value.
