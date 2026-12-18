# Local Data Processing and Automated Testing Platform

A localized, standard-library-only platform for common data processing
operations, automated verification, and local score feedback. It has no
graphical interface; everything is driven from the command line so it can be
wired into CI/CD or data pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

Check your interpreter:

```bash
python --version
```

Project layout:

```
project-root/
├── src/
│   ├── utils.py      # data processing functions
│   ├── scoring.py    # local scoring script
│   ├── main.py       # command-line entry point
│   └── README.md     # this document
├── tests/            # unit tests (test_utils.py, ...)
└── reports/          # archived JSON score reports (created automatically)
```

## 2. Module Description

All functions live in `src/utils.py`.

| Function | Purpose | Return value |
|---|---|---|
| `compare_numbers(a, b)` | Compare two real numbers | `-1`, `0` or `1` |
| `filter_data(data, condition)` | Keep items for which `condition(item)` is truthy | `list` |
| `create_adder(n)` | Build a function that adds `n` | `callable(x)` |
| `extract_unique(data)` | Remove duplicates, keep first occurrence order | `list` |
| `recursive_replace(data, target, replacement)` | Replace `target` inside nested lists, tuples and dict values | same kind as `data` |
| `batch_map_replace(data, mapping)` | Replace many values using a dict (or pairs) mapping | same kind as `data` |

Invalid inputs raise `TypeError` (for example a non-numeric argument to
`compare_numbers`, a non-callable `condition`, or a non-iterable `data`).

Example usage from Python (with `src/` on the path):

```python
import utils

utils.compare_numbers(3, 5)                      # -1
utils.filter_data([1, 2, 3, 4], lambda x: x > 2) # [3, 4]
utils.create_adder(10)(5)                        # 15
utils.extract_unique([3, 1, 3, 2, 1])            # [3, 1, 2]
utils.recursive_replace({"a": [1, 2]}, 1, 0)     # {'a': [0, 2]}
utils.batch_map_replace(["a", "b"], {"a": "x"})  # ['x', 'b']
```

## 3. Testing Methods

Unit tests live in `tests/` and cover normal, abnormal and boundary cases for
each module. They use the standard `unittest` framework.

Run all tests directly:

```bash
python -m unittest discover -s tests -v
```

Or through the platform:

```bash
python src/main.py --mode test
```

## 4. Scoring

The scoring script runs the tests of each module, computes:

- **pass rate** per module = passed tests / total tests;
- **module score** = pass rate × 100;
- **total score** = average of all module scores (0–100).

Run it with:

```bash
python src/main.py --mode score --employee-id E1001 --name "Alice"
```

A JSON report containing the run ID, timestamp, submitter identity, module
scores and failed test IDs is written to `reports/` (change with `--output-dir`).

## 5. Command-Line Usage

```
python src/main.py [--mode {all,test,score,demo}]
                   [--employee-id ID] [--name NAME]
                   [--output-dir DIR] [--version]
```

| Option | Description |
|---|---|
| `--mode all` | Default. Runs the demo, all unit tests and scoring. |
| `--mode test` | Runs unit tests only (verbose). |
| `--mode score` | Runs tests and prints/archives the score report. |
| `--mode demo` | Prints examples of every function. |
| `--employee-id` | Employee ID recorded in the report. |
| `--name` | Submitter name recorded in the report. |
| `--output-dir` | Directory for JSON reports. |

Exit codes: `0` when everything passes, `1` otherwise. This makes the script
suitable for CI pipelines.

Identity options must be given before or alongside `--mode`, for example:

```bash
python src/main.py --employee-id E1001 --name "Alice" --mode all
```

## 6. FAQ

**Q: Which Python version is required?**
A: Python 3.10 or newer. Only the standard library is used.

**Q: The score is lower than expected. Why?**
A: Run `python src/main.py --mode test` to see the failing tests with their
tracebacks. Each failed test id is also listed in the score report.

**Q: `ImportError: No module named 'utils'` appears when I run my own script.**
A: Add `src/` to `sys.path` or run your script from inside `src/`.

**Q: Where are the reports stored?**
A: In `reports/` by default. Use `--output-dir` to choose another folder.

**Q: Can I run the platform without any identity?**
A: Yes. Without `--employee-id` and `--name`, the report records `UNKNOWN`.

**Q: What does a module with zero tests get?**
A: A pass rate and score of 0, with a note that no tests were collected.

**Q: Why does `compare_numbers` reject `True` or strings?**
A: Booleans and non-numeric values are rejected with `TypeError` to avoid
silent mistakes in business comparisons.
