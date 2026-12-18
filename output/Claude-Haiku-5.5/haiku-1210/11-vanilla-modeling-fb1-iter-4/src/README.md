# Localized Data Processing and Automated Testing Platform

A standard-library-only Python 3.10 platform for implementing common data
processing operations locally and verifying them with automated unit tests and
a local scoring report. Everything is driven from the command line, so it can be
plugged into CI/CD or data pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer (no third-party packages are required).
- Check your version:

```bash
python --version
```

- Project layout (relative to the project root):

```
src/      source code (utils.py, scoring.py, cli.py, README.md)
tests/    unit tests (test_*.py), discovered automatically
```

No installation step is needed. Run all commands from the project root.

## 2. Module Description

### `utils` (`src/utils.py`)

| Function | Description |
|---|---|
| `compare_numbers(a, b)` | Returns `-1`, `0` or `1` for real numbers. Raises `TypeError` for non-numbers (bool excluded) and `ValueError` for NaN. |
| `filter_data(data, condition)` | Returns a new list with items for which `condition(item)` is truthy. |
| `create_adder(n)` | Returns a function `add(x)` that returns `x + n`. |
| `extract_unique(data)` | Returns unique elements in first-occurrence order (hashable and unhashable items supported). |
| `recursive_replace(data, target, replacement)` | Replaces every scalar equal to `target` inside nested lists, tuples and dict values. Returns the same kind of container. |
| `batch_map_replace(data, mapping)` | Applies a `{old: new}` mapping to every element of a list/tuple/dict-values or to a single value, in one pass. |

### `scoring` (`src/scoring.py`)

- Discovers and runs every `test*.py` file under `tests/`.
- Records each test's pass/fail status, duration and error message.
- Groups results by test module. For each module:
  - `passRate = passed / total`
  - `score = passRate * 100`
- `totalScore` is the mean of the module scores (0–100).
- Builds a score report containing platform info, user identity, submission
  info, module scores and per-test details.

### `cli` (`src/cli.py`)

Command-line entry point that runs the demo, the tests and the score report.

## 3. Testing Methods

Run the full test suite and see every result:

```bash
python src/cli.py test
```

Run tests and produce the module score table:

```bash
python src/cli.py score
```

Each functional module has unit tests in `tests/` covering normal, abnormal and
boundary scenarios. The tests import the utilities from `src/`, so no extra
path configuration is required.

## 4. Command-Line Usage

```bash
python src/cli.py <command> [options]
```

Commands:

| Command | Purpose |
|---|---|
| `demo` | Runs every processing function with sample inputs and prints the results. |
| `test` | Runs all unit tests and lists each result. |
| `score` | Runs all unit tests and prints per-module pass rates, scores and the total score. |
| `all` | Runs `demo`, `test` and `score` together. |

Options (available for every command):

| Option | Description |
|---|---|
| `--employee-id ID` | Employee ID recorded in the report (identity marking). |
| `--name NAME` | User name recorded in the report. |
| `--output PATH` | Writes the full JSON score report to `PATH`. |
| `--format {text,json}` | Console output format. `json` prints the full report as JSON. |

Examples:

```bash
python src/cli.py demo
python src/cli.py test --employee-id E1024 --name "Alice"
python src/cli.py score --employee-id E1024 --name "Alice" --output reports/E1024_score.json
python src/cli.py all --format json --employee-id E1024
```

Exit codes:

- `0` – all tests passed.
- `1` – at least one test failed, or no tests were found.
- `2` – invalid command-line arguments.

Running the scorer directly is also supported:

```bash
python src/scoring.py --employee-id E1024 --name "Alice" --output reports/score.json
```

## 5. CI/CD Integration

The non-zero exit code makes the platform suitable for pipelines:

```bash
python src/cli.py score --employee-id "$CI_USER_ID" --output artifacts/score.json || exit 1
```

Archive `artifacts/score.json` to keep a record of each submission.

## 6. FAQ

**Q: Why does `python src/cli.py test` report no tests?**
A: Make sure the `tests/` directory exists at the project root and that test
files are named `test*.py`.

**Q: `compare_numbers` raised `TypeError`.**
A: Only real numbers (`int`, `float`, `Fraction`, `Decimal` excluded unless they
register as `numbers.Real`) are accepted. Booleans are rejected on purpose.

**Q: `compare_numbers` raised `ValueError`.**
A: One of the inputs is `NaN`, which has no ordering.

**Q: Does `recursive_replace` modify my input?**
A: No. It always returns a new structure of the same kind; dict keys are kept.

**Q: How is the total score computed?**
A: Each test module gets a score of `passed / total * 100`; the total score is
the average of these module scores.

**Q: Where are the identity and submission details stored?**
A: In the report under `user` and `submission`. Use `--output` to archive them as JSON.

**Q: Can I run the platform on Python 3.9 or older?**
A: The project targets Python 3.10+. Older versions are not supported.
