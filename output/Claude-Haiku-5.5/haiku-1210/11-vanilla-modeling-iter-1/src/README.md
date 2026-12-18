# DataProcessingTestPlatform

A localized data processing and automated testing platform built with the
Python 3.10 standard library only. All functions and tests are driven from
the command line, so the platform can be integrated into CI/CD or data
pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer (no third-party packages required).
- Run every command from the project root directory (the folder that
  contains `src/` and `tests/`).

## 2. Module Description

| Module | Function | Description |
|---|---|---|
| `src/utils.py` | `compare_numbers(a, b)` | Returns -1/0/1 for sorting and threshold checks. |
| `src/utils.py` | `filter_data(data, condition)` | Keeps items for which `condition(item)` is true. |
| `src/utils.py` | `create_adder(n)` | Returns a function `x -> x + n`. |
| `src/utils.py` | `extract_unique(data)` | Removes duplicates, keeping first occurrences in order. |
| `src/utils.py` | `recursive_replace(data, target, replacement)` | Replaces an element in nested lists/tuples/dict values. |
| `src/utils.py` | `batch_map_replace(data, mapping)` | Maps elements through a dict across nested data. |
| `src/scoring.py` | `evaluate()` | Runs per-module tests and computes pass rates and scores. |
| `src/cli.py` | `main()` | Command-line entry point. |

Container inputs (`list`, `tuple`, `dict`) are never modified; new containers
of the same kind are returned. For `dict` inputs only values are processed.

## 3. Testing Methods

Unit tests live in the `tests/` directory, one file per module:

- `test_numeric_comparator.py`
- `test_conditional_filter.py`
- `test_dynamic_adder_generator.py`
- `test_unique_list_extractor.py`
- `test_recursive_replacer.py`
- `test_batch_mapper_replacer.py`

Run all tests:

```
python -m unittest discover -s tests -t tests
```

## 4. Command-Line Usage

```
python -m src [--employee-id ID] [--name NAME] [--mode {all,test,score,demo}] [--output PATH]
```

| Option | Meaning |
|---|---|
| `--employee-id` | Employee ID used to identify the submission. |
| `--name` | User name used to identify the submission. |
| `--mode all` | Runs demo, tests and scoring (default). |
| `--mode test` | Runs unit tests only. Exit code is 1 on failure. |
| `--mode score` | Runs tests per module and prints the score report. |
| `--mode demo` | Prints examples of every function. |
| `--output PATH` | Writes the score report as JSON to `PATH`. |

Examples:

```
python -m src --employee-id E001 --name "Alice" --mode all --output reports/E001.json
python -m src --mode test
```

## 5. Score Calculation

Each functional module's score is its pass rate multiplied by 100
(passed tests / total tests). The total score is the average of the module
scores, so a full score is 100.

## 6. FAQ

**Q: Why does scoring show 0 for a module?**
A: The test file for that module is missing from `tests/` or contains no
test cases. Check the file names listed in section 3.

**Q: Can the platform run inside a CI pipeline?**
A: Yes. Use `--mode test` and rely on the exit code (0 = success, 1 = failure).

**Q: Does `recursive_replace` change my input?**
A: No. It returns new containers and leaves the original unchanged.

**Q: Which types are rejected?**
A: `compare_numbers` and `create_adder` reject non-numeric values (booleans
included). `filter_data` requires a callable condition and a non-string
iterable. `batch_map_replace` requires a dict mapping.
