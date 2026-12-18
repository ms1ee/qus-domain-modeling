# Local Data Processing and Automated Testing Platform

## Environment Setup

- Python 3.10 or newer (standard library only, no third-party packages).

## Project Layout

- `src/utils.py` – data processing functions.
- `src/models.py` – domain model classes.
- `src/scoring.py` – test discovery, execution, and score reporting.
- `src/main.py` – command-line entry point.
- `tests/` – unit tests (`test*.py`), one class per processing function (e.g. `TestCompareNumbers`).
- `reports/` – archived score reports (JSON) and the execution log.

## Module Description

| Function | Purpose |
| --- | --- |
| `compare_numbers(a, b)` | Returns -1, 0 or 1 for numeric comparison. |
| `filter_data(data, condition)` | Filters a list with a custom condition. |
| `create_adder(n)` | Returns a function that adds `n`. |
| `extract_unique(data)` | Removes duplicates while keeping first-occurrence order. |
| `recursive_replace(data, target, replacement)` | Replaces matching elements in nested structures. |
| `batch_map_replace(data, mapping)` | Applies a batch of old→new replacements. |

## Testing

```
python src/main.py test
```

## Command-Line Usage

```
python src/main.py demo
python src/main.py test
python src/main.py score --employee-id E1001 --name "Alice" [--output-dir DIR]
python src/main.py run   --employee-id E1001 --name "Alice" [--output-dir DIR]
```

`run` executes the demo, the unit tests, and the score report in one step.
Exit code is 0 when all tests pass and 1 otherwise.

## FAQ

- **Where are reports stored?** In `reports/` by default, as `score_<employeeId>_<timestamp>_<id>.json`.
- **Why is my score 0?** No tests were discovered in `tests/`, or the directory is missing.
- **Scores are computed how?** Each test class maps to a module; module score = pass rate × 100; total score = mean of module scores.
