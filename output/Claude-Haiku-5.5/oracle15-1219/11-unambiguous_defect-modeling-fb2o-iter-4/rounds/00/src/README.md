# Local Data Processing and Automated Testing Platform

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required (standard library only).
- Run all commands from the project root directory (the folder containing `src/` and `tests/`).

## 2. Module Description

- `src/utils.py` – data processing functions:
  - `compare_numbers(a, b)` returns -1, 0 or 1.
  - `filter_data(data, condition)` keeps items for which `condition` is truthy.
  - `create_adder(n)` returns a function `x -> x + n`.
  - `extract_unique(data)` removes duplicates while preserving order.
  - `recursive_replace(data, target, replacement)` replaces matching values in nested lists, tuples and dict values.
  - `batch_map_replace(data, mapping)` maps values using a dict or a list of `(old, new)` pairs.
- `src/scoring.py` – runs unit tests, computes module pass rates and scores, and formats score reports.
- `src/platform_info.py` – platform metadata and module catalogue.
- `src/cli.py` – command-line interface.

## 3. Testing Methods

Unit tests live in the `tests/` directory. Run them and produce a score report with:

```
python -m src score
```

## 4. Command-Line Usage

```
python -m src [command] [--user-id ID] [--name NAME] [--format text|json] [--output PATH]
```

Commands:

- `run` (default): run the demo, the tests and the score report.
- `demo`: print examples of each function.
- `test`: run unit tests only. Exit code 0 when all tests pass, 1 otherwise.
- `score`: run tests and print the score report.
- `info`: show platform information.

Examples:

```
python -m src run --user-id E1001 --name "Alice" --format json --output reports/alice.json
python -m src test
```

## 5. FAQ

**Q: Why does `score` report 0 with "No tests found"?**
A: The `tests/` directory is missing or contains no `test*.py` files.

**Q: How is the total score calculated?**
A: Each test file is a module. Its score is `passed / total * 100`. The total score is the average of module scores.

**Q: Can the platform run in CI?**
A: Yes. `python -m src test` returns exit code 1 on any failure, which fails CI pipelines.
