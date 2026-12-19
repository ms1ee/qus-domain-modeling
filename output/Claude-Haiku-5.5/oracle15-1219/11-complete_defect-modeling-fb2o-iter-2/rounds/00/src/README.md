# Data Processing and Testing Platform

A localized, standard-library-only Python platform for common data processing
operations and automated verification of their correctness. It is operated entirely
from the command line, so it can be integrated into CI/CD or data pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

Run all commands from the project root directory (the directory that contains `src/` and `tests/`).

## 2. Module Description

All processing functions live in `src/utils.py`:

| Function | Purpose |
|---|---|
| `compare_numbers(a, b)` | Returns -1, 0 or 1 for numeric comparison. |
| `filter_data(data, condition)` | Returns a list of items for which `condition(item)` is truthy. |
| `create_adder(n)` | Returns a function `add(x)` that returns `x + n`. |
| `extract_unique(data)` | Returns unique items in order of first occurrence. |
| `recursive_replace(data, target, replacement)` | Replaces `target` in nested lists, tuples and dict values. |
| `batch_map_replace(data, mapping)` | Replaces every element found in `mapping` (`{old: new}`) in nested data. |

Supporting modules:

- `src/models.py` - domain classes (`User`, `Submission`, `ModuleScore`, `ScoringReport`).
- `src/scoring.py` - runs the unit tests, computes module pass rates and scores, renders reports.
- `src/cli.py` - command-line entry point.

## 3. Testing Methods

Unit tests are located in the `tests/` directory (one `test_<module>.py` per functional module).
They cover normal, abnormal and boundary scenarios.

Run the unit tests directly with the standard library:

```
python -m unittest discover -s tests -t tests
```

## 4. Command-Line Usage

Run all functions' tests and generate a local score report:

```
python -m src
```

Identify the submitter and output JSON:

```
python -m src --user-id E1001 --name "Alice" --format json
```

Other options:

- `--info` - show platform information.
- `--tests-dir DIR` - use a different test directory.
- `--report-dir DIR` - directory for archived reports (default `reports/`).
- `--no-archive` - do not write the JSON report to disk.
- `-v, --verbose` - print a short run summary.
- `--version` - print the platform version.

Exit codes: `0` when all counted tests pass, `1` when any test fails, `2` on configuration errors
(for example, a missing tests directory).

Each run writes an archived JSON report named `<submissionId>.json` to the report directory,
containing the submitter identity, timestamp, module scores, total score and failure details.

## 5. Scoring

- Pass rate of a module = passed tests / (passed + failed tests). Skipped tests are excluded.
- Module score = pass rate x 100.
- Total score = average of all module scores (0 when no tests ran), out of 100.

## 6. FAQ

**Q: The command reports "tests directory not found".**
A: Run the command from the project root, or pass the correct path with `--tests-dir`.

**Q: Why does `compare_numbers` raise `TypeError`?**
A: Only `int` and `float` values are accepted. `bool`, strings and other types are rejected on purpose.

**Q: Why does `compare_numbers` raise `ValueError`?**
A: NaN has no defined ordering, so comparisons involving NaN are rejected.

**Q: Can I use the platform in CI?**
A: Yes. The exit code is `0` only when all counted tests pass, so it can gate a pipeline step.

**Q: Where are reports saved?**
A: In `reports/` by default. Use `--report-dir` to change it, or `--no-archive` to skip archiving.
