# Data Processing & Automated Testing Platform

A localized, standard-library-only Python platform for common data processing
operations, with automated unit tests and a local scoring script. It is fully
command-line driven, so it can be integrated into CI/CD or data pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

Run all commands from the project root (the directory that contains `src/` and `tests/`).

## 2. Module Description

The top-level module is `src/utils.py`:

| Function | Description | Returns |
|---|---|---|
| `compare_numbers(a, b)` | Numeric comparison for sorting and threshold checks. | `-1`, `0` or `1` |
| `filter_data(data, condition)` | Filters a list with a custom condition function. | `list` |
| `create_adder(n)` | Creates an addition function `x -> x + n`. | `callable(x)` |
| `extract_unique(data)` | Removes duplicates, keeping the first occurrence and original order. | `list` |
| `recursive_replace(data, target, replacement)` | Replaces `target` inside nested lists/dicts (dict values are processed). | Same kind as `data` |
| `batch_map_replace(data, mapping)` | Maps many old values to new values in a single pass (dict values are processed). | Same kind as `data` |

Invalid inputs raise `TypeError` (for example, non-numeric arguments to
`compare_numbers`, a non-callable `condition`, or a non-dict `mapping`).

Supporting modules:

- `src/score.py` – discovers tests in `tests/`, runs each case, computes per-module
  pass rates and a total score, and prints/saves a report.
- `src/cli.py` – the command-line entry point.
- `src/__main__.py` – enables `python -m src`.

## 3. Testing Methods

Unit tests live in the `tests/` directory and cover normal, abnormal and boundary cases.

Run all tests with verbose output:

```bash
python -m src --run-tests
```

## 4. Command-Line Usage

```bash
# Run demo, unit tests and scoring in one command
python -m src --all --user-id E1001 --name Alice

# Run unit tests only
python -m src --run-tests

# Print the local score report
python -m src --score --user-id E1001 --name Alice

# Save the score report as JSON for archiving
python -m src --score --user-id E1001 --name Alice --output report.json

# Compare two numbers (prints -1, 0 or 1)
python -m src --compare 3 5

# Run the function demonstration
python -m src --demo
```

Options:

| Option | Meaning |
|---|---|
| `--user-id` / `--employee-id` | Employee ID or user identifier, printed in the report. |
| `--name` | User name, printed in the report. |
| `--compare A B` | Compare two numbers. |
| `--demo` | Demonstrate all functions. |
| `--run-tests` | Run unit tests with verbose output. |
| `--score` | Run tests and print the score report. |
| `--output FILE` | Write the score report as JSON (with `--score` or `--all`). |
| `--all` | Equivalent to `--demo --run-tests --score`. |

Exit code is `0` on success and non-zero if any test fails or the command errors,
which makes it suitable for CI pipelines.

## 5. Score Report

The scoring script reports, for each test module, the number of passed and total
cases and a score (pass rate × 100). The total score is the overall pass rate × 100.
A JSON report contains the same information plus the user identity and a timestamp.

## 6. FAQ

**Q: The command says `No module named src`.**
A: Run commands from the project root, using `python -m src ...`.

**Q: Tests are not discovered.**
A: Make sure test files are in `tests/` and named `test*.py`.

**Q: Why does `compare_numbers(True, 1)` raise an error?**
A: Booleans are rejected on purpose so that logical values are not confused with numbers.

**Q: Does `recursive_replace` modify my input?**
A: No. It returns new lists and dicts; the input is left unchanged.

**Q: How is a target matched inside a dict?**
A: Only dict values are processed; keys are kept as they are.

**Q: Can I use unhashable values (such as lists) in `extract_unique`?**
A: Yes. They are compared with equality instead of hashing.
