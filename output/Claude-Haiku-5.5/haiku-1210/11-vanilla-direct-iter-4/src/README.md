# Data Processing & Automated Testing Platform

A local, standard-library-only Python 3.10 platform for common data processing
operations, automated testing, and local score reporting. Everything runs from the
command line, so it can be plugged into CI/CD or data pipeline scripts.

## Environment Setup

- Python 3.10 or newer (no third-party packages required).
- Project layout:
  - `src/` – source code (`utils.py`, `scorer.py`, `main.py`)
  - `tests/` – unit tests (one `test_<module>.py` per module, managed here)
  - `reports/` – generated JSON score reports (created automatically)

## Module Description

`src/utils.py` provides:

| Function | Description |
|---|---|
| `compare_numbers(a, b)` | Returns -1 / 0 / 1 for numeric comparison. |
| `filter_data(data, condition) -> list` | Keeps items for which `condition(item)` is truthy. |
| `create_adder(n) -> callable(x)` | Returns a function that adds `n` to its argument. |
| `extract_unique(data) -> list` | Removes duplicates, keeping first occurrences in order. |
| `recursive_replace(data, target, replacement)` | Replaces `target` in nested lists/tuples/dict values. |
| `batch_map_replace(data, mapping)` | Replaces many old -> new values in one pass over nested data. |

`src/scorer.py` runs every `tests/test_*.py` file, computes per-module pass rates and
a total score (mean of module pass rates, 0–100), prints a report, and saves it as JSON.

`src/main.py` is the command-line entry point.

## Testing Methods

Run all demos, tests, and scoring:

```bash
python src/main.py
```

Run only the unit tests with verbose output:

```bash
python src/main.py --command test
```

Run only the local scoring:

```bash
python src/scorer.py --id E001 --name Alice
```

## Command-Line Usage

```
python src/main.py [--command {all,demo,test,score}] [--id ID] [--name NAME] [--no-save]
```

- `--command` – which action to run (default `all`).
- `--id` – employee ID or other identifier, recorded in the report.
- `--name` – employee name, recorded in the report and used in the file name.
- `--no-save` – do not write the JSON report to `reports/`.

The exit code is `0` when all tests pass and the total score is 100, otherwise `1`.

## FAQ

**Q: Why does scoring report 0 for a module?**
A: The test file may fail to import; the report shows a `load error` line describing it.

**Q: Where are reports stored?**
A: In `reports/`, as `score_<id>_<name>_<timestamp>.json`.

**Q: Can I use the utilities directly?**
A: Yes. Add `src/` to `sys.path` and `import utils`.

**Q: How is the total score computed?**
A: As the average of each module's pass rate, where pass rate = passed tests / total tests × 100.
