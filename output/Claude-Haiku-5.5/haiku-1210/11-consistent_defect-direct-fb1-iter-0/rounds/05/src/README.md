# Localized Data Processing and Automated Testing Platform

A standard-library-only Python 3.10 platform for common data processing
operations, automated unit testing and local score feedback. Everything is
driven from the command line, so it can be plugged into CI/CD or data
pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer (no third-party packages required).
- Recommended layout:

```
project_root/
├── src/
│   ├── utils.py      # data processing module
│   ├── score.py      # local scoring script
│   ├── main.py       # command-line entry point
│   └── README.md
├── tests/            # unit tests (test_*.py), one file per module
└── reports/          # score archives (created automatically)
```

No installation step is needed. Run all commands from the project root.

## 2. Module Description

### `utils` (`src/utils.py`)

| Function | Description |
|----------|-------------|
| `compare_numbers(a, b)` | Returns `-1`, `0` or `1`. Raises `TypeError` for non-numbers and `ValueError` for NaN. |
| `filter_data(data, condition) -> list` | Keeps the items for which `condition(item)` is truthy. |
| `create_adder(n) -> callable(x)` | Returns a function that adds `n` to its argument. |
| `extract_unique(data) -> list` | Returns the elements occurring exactly once, keeping original order. |
| `recursive_replace(data, target, replacement)` | Replaces `target` throughout lists, tuples and dict values (keys are kept). Accepts a single value too. Returns the same kind of structure. |
| `batch_map_replace(data, mapping)` | Replaces every value found in `mapping` (dict of old -> new) in one pass. Same structure rules as above. |

### `score` (`src/score.py`)

Runs each `tests/test_<module>.py` file, computes the pass rate per module,
converts it to a 0-100 score, and reports the total score (average of module
scores). Reports are printed and archived as JSON in `reports/`.

### `main` (`src/main.py`)

Command-line entry point that runs demos, unit tests and scoring.

## 3. Testing Methods

All unit tests live in `tests/`. Each functional module has its own test
file covering normal, abnormal and boundary cases.

```bash
python -m unittest discover -s tests -t tests
```

## 4. Command-Line Usage

```bash
# Run demo operations, unit tests and the score report (default)
python src/main.py

# Attach identity information (employee ID and name) for archiving
python src/main.py --id E1001 --name "Alice" all

# Demo operations only
python src/main.py run

# Unit tests only (exit code 0 on success, 1 on failure)
python src/main.py test

# Unit tests plus score report
python src/main.py --id E1001 --name "Alice" score
```

Score reports are saved to `reports/score_<id>_<timestamp>.json`.

## 5. FAQs

**Q: Why does `filter_data` keep matching items?**
A: `filter_data` retains the items that satisfy the condition. To drop
matching items instead, negate the condition, e.g.
`filter_data(data, lambda x: not is_bad(x))`.

**Q: Can `recursive_replace` replace whole lists or dicts?**
A: Lists, tuples and dicts are always traversed, so only leaf values can be
targets. Replace containers at the parent level if needed.

**Q: What does `batch_map_replace` do with unhashable values?**
A: Unhashable leaves cannot be mapping keys and are returned unchanged.

**Q: `python src/main.py` fails with an import error.**
A: Make sure you run the command from the project root and use Python 3.10+.

**Q: The score is lower than expected.**
A: Run `python src/main.py test` to see the failing tests with details.
Skipped tests are not counted as passed.
