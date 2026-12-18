# Data Processing & Automated Testing Platform

A local, standard-library-only Python 3.10 platform for common data processing
operations, with automated unit tests and a local score report. It is fully
command-line driven and suitable for CI/CD or data pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

```bash
python --version   # must be 3.10+
```

## 2. Project Layout

```
project-root/
├── src/
│   ├── utils.py      # Data processing functions
│   ├── scoring.py    # Test discovery, execution, score calculation
│   ├── main.py       # Command-line entry point
│   └── README.md     # This document
├── tests/            # Unit tests (test_*.py), managed uniformly here
└── reports/          # Generated score reports
```

## 3. Module Description

`utils` provides:

| Function | Description | Returns |
|---|---|---|
| `compare_numbers(a, b)` | Numeric comparison for sorting/thresholds | `-1`, `0`, or `1` |
| `filter_data(data, condition)` | Keeps items for which `condition(item)` is true | `list` |
| `create_adder(n)` | Builds an adder function `x -> x + n` | callable |
| `extract_unique(data)` | Removes duplicates, keeps first occurrences and order | `list` |
| `recursive_replace(data, target, replacement)` | Replaces `target` in nested lists/tuples/dicts (dict values only) | same kind as input |
| `batch_map_replace(data, mapping)` | Maps values through a dict of old -> new | same kind as input |

Errors such as wrong argument types raise `TypeError`.

## 4. Testing Methods

Unit tests live in `tests/` and cover normal, abnormal, and boundary cases.
Run them with the platform's CLI (see section 5) or directly:

```bash
python -m unittest discover -s tests -p "test_*.py"
```

## 5. Command-Line Usage

```bash
# Run demo, all tests, and the local score (default)
python src/main.py

# Only run the tests
python src/main.py --command test

# Only run the demo
python src/main.py --command demo

# Score with identity marking (employee ID and name)
python src/main.py --user-id E1001 --name "Alice" --command score

# Choose a different report directory
python src/main.py --command score --report-dir ./my_reports
```

Options:

- `--user-id`: Employee ID or other identifier (default `anonymous`).
- `--name`: User name recorded in the report (default `anonymous`).
- `--command`: `all` (default), `demo`, `test`, or `score`.
- `--report-dir`: Output directory for score reports (default `reports/`).

Exit code is `0` when all tests pass and `1` otherwise, which makes it suitable
for CI pipelines.

## 6. Scoring

- Each test module's score = passed tests / total tests × 100.
- Total score = mean of all module scores (0–100).
- Skipped tests are not counted as passed.
- Each run writes a text report named
  `score_<userid>_<name>_<timestamp>.txt` to the report directory.

## 7. FAQ

**Q: Why does the score show 0 with no tests?**
The `tests/` directory must exist and contain `test_*.py` files.

**Q: Why does `compare_numbers` reject strings?**
It only accepts real numbers (`int` or `float`, not `bool`) and raises `TypeError` otherwise.

**Q: Does `recursive_replace` modify my input?**
No. It returns new containers; the original data is unchanged.

**Q: Are dict keys replaced by `batch_map_replace`?**
No. Only dict values are processed; keys are kept.

**Q: Can I run this without arguments?**
Yes. `python src/main.py` runs everything with anonymous identity.
