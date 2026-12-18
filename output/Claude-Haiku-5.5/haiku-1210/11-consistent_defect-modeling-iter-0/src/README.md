# Localized Data Processing and Automated Testing Platform

A standard-library-only Python 3.10 platform for common data processing
operations, automated unit testing, local score feedback, and
command-line submission with identity marking. No GUI is required, so it
can be integrated into CI/CD or data pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

Clone or unzip the project, then run every command from the project root
(the directory that contains `src/` and `tests/`).

## 2. Project Layout

```
project-root/
├── src/
│   ├── __init__.py      # package marker and version
│   ├── __main__.py      # enables `python -m src`
│   ├── utils.py         # data processing functions
│   ├── scoring.py       # test execution, scoring and report rendering
│   ├── main.py          # command-line interface
│   └── README.md        # this document
├── tests/               # unit tests (managed by the team)
└── submissions/         # archived score submissions (created automatically)
```

## 3. Module Description

All processing functions live in `src/utils.py`.

| Function | Signature | Description |
|----------|-----------|-------------|
| Numeric Comparator | `compare_numbers(a, b) -> int` | Returns -1, 0 or 1. Raises `TypeError` for non-numeric input. |
| Conditional Filter | `filter_data(data, condition) -> list` | Keeps items for which `condition(item)` is truthy. Raises `TypeError` if `condition` is not callable. |
| Dynamic Adder Generator | `create_adder(n) -> callable` | Returns a function `add(x)` returning `x + n`. |
| Unique List Extractor | `extract_unique(data) -> list` | Returns elements occurring exactly once, keeping original order. |
| Recursive Replacer | `recursive_replace(data, target, replacement)` | Replaces `target` in nested lists, tuples and dict values. Returns the same kind of structure. |
| Batch Mapper & Replacer | `batch_map_replace(data, mapping)` | Applies a `{old: new}` mapping to nested data in a single pass (no chaining). |

Inputs are never modified; new structures are returned.

## 4. Testing Methods

- Unit tests are stored in `tests/` and cover normal, abnormal and boundary
  scenarios for each module.
- Run all tests with verbose output:

  ```
  python -m src test
  ```

- Tests are discovered with the standard `unittest` framework, so they can
  also be run directly with `python -m unittest discover -s tests`.

## 5. Scoring

The scoring script runs the test suite and groups the outcomes by module.
Each of the six modules is worth 100/6 points; a module's score equals its
pass rate multiplied by its share. The total score is out of 100.

Tests are assigned to modules by keywords in their test id (for example
`compare`, `filter`, `adder`, `unique`, `recursive`, `batch`).

## 6. Command-Line Usage

All commands accept identity options:

- `--employee-id ID` – employee ID of the submitter
- `--name NAME` – name of the submitter
- `--archive-dir DIR` – where submissions are archived (default `submissions/`)

Commands:

| Command | Purpose |
|---------|---------|
| `python -m src demo` | Print example results of every function |
| `python -m src test` | Run all unit tests |
| `python -m src score` | Run tests and print the score report |
| `python -m src all` | Run demo, tests and scoring in one step |

Score options:

- `--format text|json` – output format of the report (default `text`)
- `--output PATH` – additionally write the report to a file

Examples:

```
python -m src all --employee-id E1024 --name "Alice Zhang" --format json
python -m src score --employee-id E1024 --name "Alice Zhang" --output report.txt
```

Each score run is archived in a folder named `<employeeId>_<name>_<timestamp>/`
containing the report and an `identity.json` file.

Exit codes: `0` success, `1` unit test failures, `2` command-line usage error.

## 7. FAQ

**Q: Why does `python -m src` fail with "No module named src"?**
Run the command from the project root, not from inside `src/`.

**Q: The score is lower than expected.**
Check the per-module pass rates in the report. Tests that fail or are
skipped count as not passed. Run `python -m src test` to see details.

**Q: Which Python version is needed?**
Python 3.10 or newer. Only the standard library is used.

**Q: Where are submissions stored?**
In `submissions/` by default; change this with `--archive-dir`.

**Q: `filter_data` keeps or drops matching items?**
It keeps the items for which the condition returns a truthy value. To drop
items that match a rule, negate the condition, for example
`filter_data(logs, lambda line: not is_noise(line))`.
