# Data Processing & Automated Testing Platform

A standard-library-only (Python 3.10+) platform for common data processing
operations, with automated tests and a local scoring tool. It is driven entirely
from the command line, so it fits CI/CD and data pipeline scripts.

## Environment Setup

- Python 3.10 or newer. No third-party packages are required.
- Run all commands from the project root directory.

## Modules

`src/utils.py` provides:

| Function | Description |
|---|---|
| `compare_numbers(a, b)` | Returns -1, 0 or 1 for real numbers. |
| `filter_data(data, condition)` | Returns a list of items for which `condition` is true. |
| `create_adder(n)` | Returns a function `x -> x + n`. |
| `extract_unique(data)` | Returns unique elements in first-occurrence order. |
| `recursive_replace(data, target, replacement)` | Replaces `target` in nested lists, tuples and dict values. |
| `batch_map_replace(data, mapping)` | Replaces many elements at once using a dict mapping. |

## Testing Methods

Unit tests live in `tests/` and cover normal, abnormal and boundary cases.
Run them with:

```
python src/main.py test
```

## Command-Line Usage

```
python src/main.py [--id ID] [--name NAME] {demo,test,score,all}
```

- `demo`: runs the data processing demonstration.
- `test`: runs all unit tests.
- `score`: runs the tests, prints per-module pass rates and total score, and archives a JSON report in `reports/`.
- `all` (default): runs demo, tests and scoring.

Identity is recorded in the score report, e.g.:

```
python src/main.py --id E001 --name Alice score
python src/score.py --id E001 --name Alice
```

## FAQ

**Q: Why is my score below 100?**
A: The total score is the average of module pass rates. Check the list of failed
tests printed at the end of the report.

**Q: Where are reports stored?**
A: In the `reports/` directory, one JSON file per run, named with the user ID and timestamp.

**Q: Which Python version is needed?**
A: Python 3.10 or newer.
