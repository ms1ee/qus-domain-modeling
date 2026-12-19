# Data Processing & Automated Testing Platform

A localized platform for common data processing, transformation and validation
operations, with automated tests and local scoring. Standard library only.
Everything is driven from the command line, so it fits CI/CD and pipelines.

## 1. Environment Setup

- Python 3.10 or newer (no third-party packages required).
- Clone or copy the project so that the layout is:

```
project-root/
├── src/          # source code (this directory)
│   ├── main.py
│   ├── scoring.py
│   ├── utils/
│   └── README.md
├── tests/        # unit tests, files named test_<module>.py
└── reports/      # created automatically by scoring runs
```

No installation step is needed.

## 2. Module Description

Package `utils` (`src/utils/`):

| Function | Description |
|---|---|
| `compare_numbers(a, b)` | Returns -1, 0 or 1 for `a < b`, `a == b`, `a > b`. Raises `TypeError` for non-numbers, `ValueError` for NaN. |
| `filter_data(data, condition)` | Returns a new list with items for which `condition(item)` is truthy. |
| `create_adder(n)` | Returns a function `add(x)` returning `x + n`. |
| `extract_unique(data)` | Returns elements occurring exactly once, in original order. |
| `recursive_replace(data, target, replacement)` | Replaces `target` in nested lists, tuples and dict values. Returns the same kind of structure. |
| `batch_map_replace(data, mapping)` | Maps elements through a dict, or a list of dict/pair groups, in one pass. Returns the same kind of structure. |

Scoring (`src/scoring.py`): runs each `tests/test_<module>.py`, computes the
pass rate per module (score = pass rate × 100), and the total score as the
mean of module scores. Reports are saved as JSON in `reports/`.

Command line (`src/main.py`): subcommands `run`, `test`, `score`, `all`.

## 3. Testing Methods

Run all unit tests and scoring from the project root:

```
python src/main.py test
python src/main.py score --user-id E1001 --name "Alice"
```

Tests use the standard `unittest` framework; each module has its own file in
`tests/` covering normal, abnormal and boundary cases.

## 4. Command-Line Usage

```
python src/main.py run                       # run all data processing demos
python src/main.py test                      # run unit tests (exit code 1 on failure)
python src/main.py score --user-id ID --name NAME   # score and archive report
python src/main.py all --user-id ID --name NAME     # demo + tests + scoring
```

Identity options:
- `--user-id`: employee ID or user identifier (falls back to the `USER_ID` environment variable).
- `--name`: display name recorded in the report.

## 5. FAQ

**Q: `filter_data` description is ambiguous about whether matching items are kept or dropped. Which is it?**
A: The implementation keeps items for which the condition is true. To drop
matching items, pass a condition that negates your test, e.g.
`filter_data(data, lambda x: not is_bad(x))`.

**Q: Why does `python src/main.py score` report 0 modules?**
A: The `tests/` directory was not found next to `src/`. Run the command from
anywhere, but keep the project layout described above.

**Q: A module shows a load error.**
A: The test file raised an exception on import. Check the file for syntax or
import errors; the module is counted as failed.

**Q: Where are reports stored?**
A: In `reports/` at the project root, as `score_<user-id>_<timestamp>.json`.

**Q: Does `compare_numbers` accept strings?**
A: No. Only real numbers (int, float, Fraction, Decimal-compatible reals) are accepted; booleans are rejected.

**Q: Are input lists modified?**
A: No. All functions return new objects.
