# Data Processing & Automated Testing Platform

A localized, standard-library-only Python 3.10 platform for common data
processing operations, automated unit testing, and local score feedback.
No frontend is required; everything runs from the command line, so it can be
integrated into CI/CD or data pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party dependencies are needed.

Run all commands from the project root (the directory that contains `src/`
and `tests/`).

## 2. Module Description

| Module | Function | Description |
|---|---|---|
| `src/utils.py` | `compare_numbers(a, b)` | Returns -1, 0 or 1 for real numbers. |
| `src/utils.py` | `filter_data(data, condition)` | Keeps items for which `condition(item)` is true. |
| `src/utils.py` | `create_adder(n)` | Returns a function `x -> x + n`. |
| `src/utils.py` | `extract_unique(data)` | Removes duplicates, keeping first-occurrence order. |
| `src/utils.py` | `recursive_replace(data, target, replacement)` | Replaces leaf values equal to `target` inside nested lists, tuples and dicts (dict values only). |
| `src/utils.py` | `batch_map_replace(data, mapping)` | Maps leaf values through a dict, recursively. |
| `src/scoring.py` | `run_scoring()` | Runs unit tests per module and computes pass rates and scores. |
| `src/cli.py` | `main()` | Command-line entry point. |

## 3. Testing Methods

Unit tests live in the `tests/` directory (module `tests/test_utils.py`).
Test method names must start with `test_<function_name>` so that the scoring
script can attribute them to the correct module, for example
`test_compare_numbers_normal`, `test_filter_data_boundary`.

Run all tests with the standard library:

```
python -m unittest discover -s tests -t . -v
```

## 4. Command-Line Usage

```
python -m src --help
python -m src demo
python -m src compare 3 7
python -m src unique 1 2 2 3 1
python -m src score --employee-id E1001 --name "Alice" --output submission_report.json
python -m src score --min-score 90
```

- `score` runs every module's tests, prints the score table with pass rates
  and total score, and writes a submission JSON file containing the submitter
  identity (`--employee-id`, `--name`), the command record and the report.
- `--min-score` makes the command exit with status 1 when the total score is
  below the given value, which is useful in CI pipelines.
- Errors such as invalid input types produce a message on stderr and exit
  status 2.

## 5. Scoring

Each of the six processing modules contributes equally to the total score:

- `pass_rate = passed tests / total tests` for the module
- `module score = pass_rate * 100`
- `total score = average of module scores`

## 6. FAQ

**Q: The score shows 0 for every module.**
A: Check that `tests/test_utils.py` exists and is importable. The score report
prints warnings when the test module cannot be imported.

**Q: A module has 0 tests.**
A: Test method names must start with `test_<function_name>`.

**Q: Why does `compare_numbers` reject `True`?**
A: Booleans are rejected on purpose so that logical values are not silently
treated as numbers.

**Q: Where is the submission file written?**
A: To `submission_report.json` in the current directory by default; use
`--output` to change it.
