# DataOps Local Toolkit

A localized data processing and automated testing platform for data engineering
and business analytics teams. It uses only the Python 3.10 standard library and
is fully driven from the command line, so it can be integrated into CI/CD or
data pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer (standard library only, no third-party packages).
- Run every command from the project root directory (the directory that contains `src/` and `tests/`).

No installation step is required.

## 2. Project Layout

```
src/
  __init__.py      package marker
  __main__.py      enables `python -m src`
  utils.py         data processing module (six operations)
  metadata.py      platform metadata, modules and command descriptions
  scoring.py       test execution, module pass rates and score reports
  cli.py           command-line interface
  README.md        this document
tests/             unit tests (normal, abnormal and boundary scenarios)
```

## 3. Module Description

### Data Processing Module (`src/utils.py`)

| Function | Purpose | Business scenario |
|----------|---------|-------------------|
| `compare_numbers(a, b)` | Returns `-1`, `0` or `1` for numeric comparison. | Sorting, threshold judgment |
| `filter_data(data, condition) -> list` | Keeps items for which `condition(item)` is truthy. | Data cleaning, log filtering |
| `create_adder(n) -> callable(x)` | Generates an addition function for `n`. | Parameterized configuration, batch correction |
| `extract_unique(data) -> list` | Removes duplicates, keeping first occurrences in order. | Log and user ID deduplication |
| `recursive_replace(data, target, replacement)` | Replaces matching leaf values in nested lists, tuples and dict values. | Configuration templates, data migration |
| `batch_map_replace(data, mapping)` | Replaces every value found as a key of `mapping` in one pass. | Vocabulary, label and ID mapping |

`recursive_replace` and `batch_map_replace` return the same kind of container they receive.
For dicts, only the values are processed; keys are left unchanged.

### Automated Testing and Feedback (`src/scoring.py`)

- Discovers and runs every `test*.py` file in `tests/`.
- Records each test case's id, module, scenario type (normal / abnormal / boundary), expected result and status.
- Computes per-module pass rate and score (`pass rate × 100`), and a total score (average of module scores).
- Renders the report as text or JSON.

## 4. Testing Methods

Run all unit tests with the built-in runner:

```
python -m unittest discover -s tests -t tests
```

Or run the full pipeline (demo, tests and score) through the CLI:

```
python -m src.cli test
python -m src.cli score
```

## 5. Command-Line Usage

```
python -m src.cli [--employee-id ID] [--name NAME] [--format text|json]
                  [--output FILE] [--tests-dir DIR] [COMMAND]
```

| Command | Description |
|---------|-------------|
| `all` (default) | Runs the demo, unit tests and score report in one step. |
| `demo` | Shows example output for every operation. |
| `test` | Runs the unit test suite and prints a summary. |
| `score` | Runs tests and prints the score report. |
| `info` | Shows platform metadata, modules and commands. |

Options:

- `--employee-id` / `--name`: identify the submitter; printed in the header and stored in the archive.
- `--format`: `text` (default) or `json` for the score report.
- `--output FILE`: archive the submission, identity and score report as JSON.
- `--tests-dir DIR`: use a different test directory (default `tests/`).

Examples:

```
python -m src.cli
python -m src.cli --employee-id E1001 --name Alice all
python -m src.cli --format json score --output reports/E1001.json
```

Exit codes: `0` when all test cases pass; `1` otherwise (including when no tests are found). This makes the commands usable as CI gates.

## 6. FAQ

**Q: Why does `score` report 0?**
A: The `tests/` directory is missing or contains no test modules, or some test modules failed to import. Run `python -m src.cli test` to see the error details.

**Q: Why does `python src/cli.py` fail?**
A: Run the CLI as a module from the project root: `python -m src.cli`.

**Q: Does `extract_unique` treat `1` and `1.0` as the same element?**
A: Yes, following Python equality and hashing rules (`True` also equals `1`).

**Q: Are `compare_numbers` inputs like strings accepted?**
A: No. Only `int` and `float` values are accepted; `bool` and `NaN` raise errors.

**Q: Can `batch_map_replace` chain replacements (e.g. `a -> b` then `b -> c`)?**
A: No. Replacements are applied in a single pass, so mapped values are never remapped.

**Q: Where are the archived results stored?**
A: Only when `--output` is given; the JSON file is written to the specified path.
