# Localized Data Processing and Automated Testing Platform

Version 1.0.0

A local, standard-library-only platform for common data processing operations,
automated unit testing and local score feedback. It has no graphical interface;
everything is driven from the command line, so it can be integrated into CI/CD
or data pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required (standard library only).

Recommended layout (project root contains `src/` and `tests/`):

```
project-root/
├── src/
│   ├── cli.py          # command-line entry point
│   ├── utils.py        # data processing module
│   ├── models.py       # domain model dataclasses
│   ├── scoring.py      # test execution and score computation
│   └── README.md       # this document
└── tests/              # unit tests (test*.py), managed by the team
```

Check the installation:

```
python --version
python src/cli.py --version
```

## 2. Module Description

### Data Processing Module (`src/utils.py`)

| Function | Purpose |
|----------|---------|
| `compare_numbers(a, b)` | Returns `-1`, `0` or `1` for real numbers `a < b`, `a == b`, `a > b`. Raises `TypeError` for non-numbers and `ValueError` for NaN. |
| `filter_data(data, condition) -> list` | Returns the items for which `condition(item)` is truthy, keeping order. |
| `create_adder(n) -> callable(x)` | Returns a function that adds `n` to its argument. |
| `extract_unique(data) -> list` | Returns the first occurrence of each element, keeping the original order. Works with unhashable items too. |
| `recursive_replace(data, target, replacement)` | Replaces every element equal to `target` in nested lists, tuples and dicts (dict values only). Returns the same container kind. |
| `batch_map_replace(data, mapping)` | Replaces elements using a dict `{old: new}` in a single pass. Returns the same container kind. |

Example:

```python
import sys
sys.path.insert(0, "src")
import utils

utils.compare_numbers(3, 5)                       # -1
utils.filter_data([1, 2, 3, 4], lambda x: x > 2)  # [3, 4]
utils.create_adder(10)(5)                         # 15
utils.extract_unique([3, 1, 3, 2, 1])             # [3, 1, 2]
utils.recursive_replace({"a": ["x"]}, "x", "y")   # {"a": ["y"]}
utils.batch_map_replace(["a", "b"], {"a": "1"})   # ["1", "b"]
```

### Domain Model (`src/models.py`)

Dataclasses for the platform, processing functions, test results, module scores,
score reports, user identity and execution runs.

### Scoring (`src/scoring.py`)

- Discovers and runs all `tests/test*.py` files with `unittest`.
- Maps each test to a processing function by its name (for example a test called
  `test_compare_numbers_normal` belongs to `compare_numbers`).
- For each function: `pass rate = passed / total mapped tests`.
- Each function is worth an equal share of 100 points: `score = pass rate × (100 / 6)`.
- The total score is the sum of all function scores.

## 3. Testing Methods

Unit tests live in `tests/` and must be named `test*.py`. Each functional module
should have independent tests covering normal, abnormal and boundary scenarios.
Name test methods after the function they verify (e.g. `test_extract_unique_empty`)
so that they are counted towards the correct score.

Run all tests and the score report:

```
python src/cli.py test      # list every test with its status
python src/cli.py run       # tests + full score report
```

Standard unittest discovery also works:

```
python -m unittest discover -s tests -p "test*.py"
```

## 4. Command-Line Usage

```
python src/cli.py [--employee-id ID] [--name NAME] [--format text|json] [--output FILE] COMMAND
```

| Command | Description |
|---------|-------------|
| `run` (default) | Runs all tests and prints the score report. |
| `test` | Runs all tests and lists each result. |
| `score` | Runs tests and prints only the score report. |
| `demo` | Shows example outputs of every processing function. |

Options may be placed before or after the command:

```
python src/cli.py run --employee-id E1001 --name "Alice"
python src/cli.py score --format json --output reports/E1001.json
python src/cli.py test --output reports/test_results.json
python src/cli.py demo
python src/cli.py --help
```

Exit codes:

- `0` – all tests passed (or `score`/`demo` completed).
- `1` – at least one test failed or errored, no tests were found, or a `test` run had failures.
- `2` – invalid command-line arguments.

Use `--employee-id` and `--name` to mark who ran the tests; the identity is printed in
the report and stored in JSON output, which makes archiving results easier.

## 5. FAQ

**Q: The score is 0 even though I wrote code.**
A: Tests must be inside `tests/` with file names matching `test*.py`, and test method
names should contain the function name (for example `test_create_adder_negative`).
Also check that the module is importable: `src/` must be on `sys.path`, which the CLI
does automatically.

**Q: Why does `compare_numbers` raise `TypeError` for `True`?**
A: Booleans are rejected on purpose so that logical values are not silently compared
as numbers.

**Q: Does `batch_map_replace` replace values produced by the mapping?**
A: No. Replacement is a single pass, so `{"a": "b", "b": "c"}` maps `"a"` to `"b"` and
does not continue to `"c"`.

**Q: Are dict keys processed by `recursive_replace` / `batch_map_replace`?**
A: No. Only dict values are processed; keys are kept as they are.

**Q: Can I use the platform in CI?**
A: Yes. Use `python src/cli.py run --format json --output reports/score.json` and check
the exit code. Exit code `1` means at least one test failed.

**Q: Python version errors.**
A: The code requires Python 3.10+ (it uses `list[...]` type hints and `dataclasses`
features available from 3.10).

**Q: Where are the reports saved?**
A: Reports are printed to standard output. Use `--output FILE` to also write them to a file;
parent directories are created automatically.
