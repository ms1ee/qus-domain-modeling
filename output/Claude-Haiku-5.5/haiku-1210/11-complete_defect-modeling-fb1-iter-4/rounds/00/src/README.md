# Localized Data Processing and Automated Testing Platform

A standard-library-only Python 3.10 platform for common data processing operations
and automated, scored unit testing. It runs entirely from the command line and is
suitable for CI/CD and data pipeline integration.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

```bash
python --version   # should print Python 3.10.x or newer
```

Project layout:

```
project_root/
├── src/
│   ├── utils.py       # Data processing functions
│   ├── scoring.py     # Test runner, scoring, and report generation
│   ├── main.py        # Command-line entry point
│   └── README.md      # This document
└── tests/             # Unit tests (test_*.py), managed uniformly here
```

## 2. Module Description

`src/utils.py` provides the following functions:

| Function | Purpose |
| --- | --- |
| `compare_numbers(a, b)` | Returns `-1`, `0`, or `1`. Rejects non-numbers and NaN. |
| `filter_data(data, condition) -> list` | Keeps items for which `condition(item)` is truthy, preserving order. |
| `create_adder(n) -> callable(x)` | Returns a function that adds `n` to its argument. |
| `extract_unique(data) -> list` | Returns first-occurrence unique elements in original order. |
| `recursive_replace(data, target, replacement)` | Replaces `target` in nested lists, tuples, and dict values. Returns the same kind. |
| `batch_map_replace(data, mapping)` | Applies many `old -> new` replacements in one pass. `mapping` is a dict or a list of pairs. |

Matching in replacement functions uses strict equality (same type and equal value),
so `True` is not treated as `1`.

`src/scoring.py` discovers all `tests/test_*.py` files, runs them, and computes:

- **Module pass rate** = passed tests / total tests in that module.
- **Module score** = module pass rate × 100.
- **Total score** = average of all module scores.
- **Overall pass rate** = passed tests / all tests.

Each test module `tests/test_<name>.py` is reported as module `<name>`.

## 3. Testing Methods

Run all tests and get the score report:

```bash
python src/main.py run
```

Standard unittest runner (from the project root):

```bash
python -m unittest discover -s tests -t tests
```

Each test is classified as `normal`, `abnormal`, or `boundary` based on its name
(for example, names containing `invalid`, `error`, or `type` are abnormal; names
containing `boundary`, `edge`, `empty`, or `zero` are boundary).

## 4. Command-Line Usage

### 4.1 One-click test and scoring

```bash
python src/main.py run
python src/main.py run --employee-id E1024 --name "Alice"
python src/main.py run --format json --output reports/score.json
```

- Exit code `0`: every test passed.
- Exit code `1`: at least one test failed or no tests were found.

### 4.2 Data processing operations

```bash
python src/main.py process --op compare --a 3 --b 5
python src/main.py process --op filter --data "[1, 5, 9]" --condition gt:4
python src/main.py process --op adder --n 10 --data "[1, 2, 3]"
python src/main.py process --op unique --data "[1, 1, 2, 3, 2]"
python src/main.py process --op replace --data "{\"a\": [1, 2]}" --target 1 --replacement 0
python src/main.py process --op map --data "[\"a\", \"b\"]" --mapping "{\"a\": \"x\"}"
```

Supported conditions for `--condition`: `truthy`, or `<op>:<number>` where
`op` is one of `gt`, `ge`, `lt`, `le`, `eq`, `ne`.

Add `--employee-id` and `--name` to any `process` call to wrap the output with
submitter identity.

### 4.3 Exit codes for `process`

- `0`: success.
- `2`: invalid input or missing required arguments (message on stderr).

## 5. FAQ

**Q: Why does `run` exit with code 1 even though most tests pass?**
A: Exit code `1` is returned unless the overall pass rate is 100%. Check the
"Failed / skipped tests" section of the report.

**Q: The report says "no tests found".**
A: Make sure the `tests/` directory exists at the project root and contains files
named `test_*.py`.

**Q: Can I use dictionaries as input to `filter_data`?**
A: No. `filter_data` accepts lists or tuples. Use `recursive_replace` or
`batch_map_replace` for dict values.

**Q: Why are `1` and `True` treated differently in replacements?**
A: Replacement uses strict type-and-value equality to avoid accidental matches.

**Q: Does the platform need internet access or third-party packages?**
A: No. Only the Python 3.10 standard library is used.

**Q: How do I archive results for a team member?**
A: Pass `--employee-id` and `--name` to `run`, and save with `--output`. The
identity is stored in the report.
