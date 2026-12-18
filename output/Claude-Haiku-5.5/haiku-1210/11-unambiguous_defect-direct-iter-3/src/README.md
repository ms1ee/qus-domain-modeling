# Localized Data Processing and Automated Testing Platform

A standard-library-only Python 3.10 toolkit for common data processing operations,
with automated unit tests and local score feedback. It is driven entirely by the command line.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

```bash
python --version   # should print Python 3.10.x or newer
```

## 2. Project Layout

```
project/
├── src/
│   ├── __init__.py
│   ├── main.py          # command-line entry point
│   ├── scoring.py       # runs tests and computes pass rates / scores
│   ├── README.md
│   └── utils/           # data processing module
│       ├── __init__.py
│       ├── comparator.py    # compare_numbers
│       ├── filters.py       # filter_data
│       ├── adder.py         # create_adder
│       ├── uniques.py       # extract_unique
│       └── replacers.py     # recursive_replace, batch_map_replace
└── tests/               # unit tests (test_<module>.py)
```

## 3. Module Description

| Function | Description | Returns |
|---|---|---|
| `compare_numbers(a, b)` | Compares two real numbers. | `-1`, `0` or `1` |
| `filter_data(data, condition)` | Keeps items for which `condition(item)` is truthy. | `list` |
| `create_adder(n)` | Builds an adder function `x -> x + n`. | callable |
| `extract_unique(data)` | Removes duplicates, keeping first-occurrence order. | `list` |
| `recursive_replace(data, target, replacement)` | Replaces `target` at any depth in lists, tuples and dict values. | same kind as `data` |
| `batch_map_replace(data, mapping)` | Replaces each element found as a key of `mapping` with its value, at any depth. | same kind as `data` |

Notes:
- Inputs are never mutated; new structures are returned.
- Dict keys are not processed; only dict values are.
- `compare_numbers` rejects non-numeric types, booleans and NaN.

## 4. Testing Methods

Unit tests live in `tests/` and cover normal, abnormal and boundary cases.

Run the tests and the score report:

```bash
python src/main.py --skip-demo
```

Run the unit tests directly with the standard library:

```bash
python -m unittest discover -s tests -v
```

## 5. Command-Line Usage

```bash
# Run demo + tests + score report
python src/main.py

# Mark the submission with identity
python src/main.py --user-id E001 --name Alice

# Save the score report as JSON for archiving
python src/main.py --user-id E001 --name Alice --report reports/E001.json

# Only run the tests and scoring
python src/main.py --skip-demo --user-id E001 --name Alice

# Only run the functional demo
python src/main.py --skip-tests
```

Exit codes: `0` when all tests pass, `1` otherwise (including when no tests are found).
This makes the command suitable for CI/CD pipelines.

## 6. Score Calculation

- Each test module (`test_<module>.py`) gets a score: `passed / total × 100`.
- The total score is `total passed / total tests × 100`.
- Both are rounded to two decimal places.

## 7. FAQ

**Q: Why does `python src/main.py` fail to import `utils`?**
A: `main.py` adds the `src/` directory to `sys.path` automatically. Make sure you run it from the project root or with an absolute path.

**Q: Can I use the library from my own script?**
A: Yes. Add `src/` to `sys.path`, then `from utils import compare_numbers, ...`.

**Q: Does `filter_data` accept generators?**
A: Yes, any iterable is accepted.

**Q: Why is `True` rejected by `compare_numbers`?**
A: Booleans are technically integers in Python, but are almost always a logic error in numeric comparisons, so they are rejected with a `TypeError`.

**Q: Does `extract_unique` work with unhashable items such as dicts?**
A: Yes. Unhashable items are deduplicated by equality, which is slower (O(n²) for those items).

**Q: Are the input structures modified by the replacers?**
A: No. New lists, tuples and dicts are returned.
