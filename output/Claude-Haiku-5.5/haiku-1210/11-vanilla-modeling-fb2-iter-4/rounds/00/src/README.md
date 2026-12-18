# DataProc Local Platform

A localized data processing and automated testing platform. It implements common
data processing, transformation and validation operations in pure Python and
verifies their correctness with automated unit tests and a local score report.
There is no GUI: everything is driven from the command line, so the platform
can be plugged into CI/CD or data pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party dependencies (standard library only).

Run all commands from the project root directory (the directory that contains `src/`):

```bash
python --version      # should print Python 3.10.x or newer
```

## 2. Project Layout

```
.
├── src/
│   ├── __init__.py     # package metadata
│   ├── __main__.py     # enables `python -m src`
│   ├── utils.py        # data processing module
│   ├── scoring.py      # test discovery, pass-rate and score calculation
│   ├── cli.py          # command-line interface
│   └── README.md       # this document
└── tests/              # unit tests (test_<module>.py), discovered automatically
```

## 3. Module Description

All functions live in `src/utils.py`.

| Function | Signature | Description |
|----------|-----------|-------------|
| Numeric Comparator | `compare_numbers(a, b)` | Returns `-1`, `0` or `1`. Raises `TypeError` for non-real numbers and `ValueError` for NaN. |
| Conditional Filter | `filter_data(data, condition) -> list` | Keeps items for which `condition(item)` is truthy. |
| Dynamic Adder Generator | `create_adder(n) -> callable(x)` | Returns a function that adds `n` to its argument. |
| Unique List Extractor | `extract_unique(data) -> list` | Removes duplicates while keeping first-occurrence order. Works with unhashable items. |
| Recursive Replacer | `recursive_replace(data, target, replacement)` | Replaces `target` inside nested lists, tuples and dicts (dict values are processed, keys are kept). Returns the same kind of structure. |
| Batch Mapper & Replacer | `batch_map_replace(data, mapping)` | Replaces many elements at once using a dict or an iterable of `(old, new)` pairs. Each element is replaced at most once. |

Example:

```python
from src.utils import compare_numbers, filter_data, create_adder, extract_unique
from src.utils import recursive_replace, batch_map_replace

compare_numbers(3, 7)                              # -1
filter_data([1, 2, 3, 4], lambda x: x > 2)         # [3, 4]
create_adder(10)(5)                                # 15
extract_unique([3, 1, 3, 2, 1])                    # [3, 1, 2]
recursive_replace({"a": ["x", {"b": "x"}]}, "x", "y")
# {'a': ['y', {'b': 'y'}]}
batch_map_replace(["cat", "dog"], {"cat": "feline", "dog": "canine"})
# ['feline', 'canine']
```

## 4. Testing

Unit tests live in the `tests/` directory and follow the naming convention
`test_<module>.py` (for example `tests/test_utils.py`). Each functional module
should cover normal, abnormal and boundary scenarios.

Run the whole test suite:

```bash
python -m src test
```

Equivalent standard-library command:

```bash
python -m unittest discover -s tests -p "test_*.py" -t tests
```

## 5. Local Score Feedback

The scoring script runs every test case individually, groups the results by
module, and computes:

- **Pass rate** per module = passed tests / total tests.
- **Module score** = pass rate × 100.
- **Total score** = average of all module scores (0 - 100).

Print the score report:

```bash
python -m src score
```

Export a JSON report and archive it with your identity:

```bash
python -m src score --employee-id E001 --name "Alice" --format json --output reports/E001_score.json
```

## 6. Command-Line Usage

| Command | Purpose |
|---------|---------|
| `python -m src demo` | Shows example output of every function. |
| `python -m src test` | Runs all unit tests with verbose output. Exit code `0` on success, `1` on failure. |
| `python -m src score` | Runs tests and prints the score report. |
| `python -m src all` | Runs demo, tests and score report in one go. |
| `python -m src --version` | Prints the platform version. |

Common options:

| Option | Applies to | Description |
|--------|------------|-------------|
| `--employee-id ID` | all commands | Submitter employee ID, shown in the report. |
| `--name NAME` | all commands | Submitter name, shown in the report. |
| `--format {text,json}` | `score`, `all` | Report format (default `text`). |
| `--output PATH` | `score`, `all` | Archive the report to a file (directories are created as needed). |

Options must be placed after the command name, for example:

```bash
python -m src all --employee-id E001 --name "Alice" --format text --output reports/run.txt
```

## 7. CI/CD Integration

`python -m src all` returns exit code `1` when any test fails, so it can be used
directly as a pipeline step:

```bash
python -m src all --employee-id "$EMPLOYEE_ID" --name "$SUBMITTER" --output reports/ci_score.txt
```

## 8. FAQ

**Q: Why does `python -m src` say "No module named src"?**
Run the command from the project root, the directory that directly contains `src/`.

**Q: My tests are not found.**
Make sure test files are placed in `tests/` and named `test_<module>.py`. The
module name in the score report is taken from the file name.

**Q: `compare_numbers` raises `TypeError`.**
Only real numbers (`int`, `float`, `Fraction`, `Decimal` and similar) are accepted.
Booleans and strings are rejected on purpose.

**Q: Does `batch_map_replace` replace chained values?**
No. Each element is looked up once in the mapping, so `{"a": "b", "b": "c"}`
maps `"a"` to `"b"`, not to `"c"`.

**Q: Why does my module score show 0%?**
The module has no passing test cases. Check the `python -m src test` output for
failures or import errors.

**Q: Does the platform need an internet connection or extra packages?**
No. It uses only the Python 3.10+ standard library.
