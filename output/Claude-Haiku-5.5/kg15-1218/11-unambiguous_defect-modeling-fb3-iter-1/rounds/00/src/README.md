# Localized Data Processing and Automated Testing Platform

Version 1.0.0

A standard-library-only Python platform for running common data processing
operations locally, verifying them with automated unit tests, and obtaining a
local score report. It is fully driven from the command line and suits CI/CD
and data pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

Project layout:

```
project-root/
├── src/
│   ├── main.py      # command-line entry point
│   ├── scoring.py   # test runner, module pass rates, score reports
│   ├── utils.py     # data processing operations
│   └── README.md    # this document
└── tests/           # unit tests (test_*.py), managed by unittest
```

## 2. Module Description

`utils.py` provides the Data Processing Module:

| Operation | Signature | Description |
|-----------|-----------|-------------|
| Numeric Comparator | `compare_numbers(a, b) -> int` | Returns -1, 0 or 1. Raises `TypeError` for non-numbers and `ValueError` for NaN. |
| Conditional Filter | `filter_data(data, condition) -> list` | Keeps items for which `condition(item)` is truthy. |
| Dynamic Adder Generator | `create_adder(n) -> callable(x)` | Returns a function that adds `n` to its argument. |
| Unique List Extractor | `extract_unique(data) -> list` | Removes duplicates while preserving first-occurrence order. |
| Recursive Replacer | `recursive_replace(data, target, replacement)` | Replaces `target` inside nested lists, tuples and dict values. Returns the same kind of object. |
| Batch Mapper & Replacer | `batch_map_replace(data, mapping)` | Replaces elements using a dict of old -> new values in one pass. Returns the same kind of object. |

`scoring.py` discovers the tests in `tests/`, runs each test case, groups
results by module (the test file name without the `test_` prefix), and
computes:

- `passRate` = passed tests / total tests of the module
- `score` = `passRate * 100` (rounded to two decimals)
- `totalScore` = mean of all module scores

## 3. Testing Methods

Run every unit test with the standard library:

```
python -m unittest discover -s tests -p "test_*.py"
```

Or run the full pipeline (tests + scoring) through the platform entry point
described below.

## 4. Command-Line Usage

Run everything (demo is optional) with a single command:

```
python src/main.py
```

Common options:

| Option | Description |
|--------|-------------|
| `--employee-id ID` | Employee ID for result archiving (requires `--name`). |
| `--name NAME` | Submitter name (requires `--employee-id`). |
| `--format {text,json}` | Output format of the score report (default `text`). |
| `--tests-dir DIR` | Test directory (default `tests/` in the project root). |
| `--output FILE` | Also archive the report to a file. |
| `--demo` | Print examples of every data processing operation. |
| `--no-tests` | Skip tests and scoring (useful with `--demo`). |
| `--version` | Show the platform version. |

Examples:

```
python src/main.py --employee-id E1001 --name "Alice" --format json --output reports/alice.json
python src/main.py --demo --no-tests
```

Exit codes: `0` when all tests pass (or tests are skipped), `1` when any test
fails or is skipped, `2` when the tests directory cannot be found.

## 5. FAQ

**Q: Why does the score show less than 100?**
A: At least one test case in a module failed or was skipped. The failing test
ids are listed at the end of the text report.

**Q: How are modules determined?**
A: Each test file `tests/test_<module>.py` forms one module, e.g.
`test_filter_data.py` is scored as module `filter_data`.

**Q: Are the input collections modified?**
A: No. All operations return new objects.

**Q: Can I use the platform in CI?**
A: Yes. Use the exit code of `python src/main.py` as the job status and
archive the output with `--output`.

**Q: Why must `--employee-id` and `--name` be given together?**
A: They form a single submission identity, so that reports can be traced to a person.
