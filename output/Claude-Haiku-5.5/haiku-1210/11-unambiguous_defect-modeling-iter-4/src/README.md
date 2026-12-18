# Localized Data Processing and Automated Testing Platform

A standard-library-only Python 3.10 platform for common data processing
operations, automated unit testing, and local score feedback. It is driven
entirely from the command line, so it can be dropped into CI/CD or data
pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer (no third-party packages required).
- Run every command from the project root directory (the folder that contains
  `src/` and `tests/`).

```bash
python --version   # should print Python 3.10.x or newer
```

## 2. Project Layout

```
src/
  __init__.py      package metadata
  __main__.py      entry point for `python -m src`
  utils.py         data processing functions
  scoring.py       local scoring script (pass rates, scores, reports)
  cli.py           command-line interface
  README.md        this guide
tests/
  test_<module>.py one unit test file per functional module
```

## 3. Module Description

`src/utils.py` implements six processing functions:

| Function | Purpose |
| --- | --- |
| `compare_numbers(a, b)` | Returns `-1`, `0` or `1`. Raises `TypeError` for non-numbers and `ValueError` for NaN. |
| `filter_data(data, condition)` | Returns a list of items for which `condition(item)` is truthy. |
| `create_adder(n)` | Returns a function `add(x)` that computes `x + n`. |
| `extract_unique(data)` | Returns unique elements in first-occurrence order (works with unhashable items). |
| `recursive_replace(data, target, replacement)` | Replaces `target` inside nested lists, tuples and dicts (dict values only; keys are kept). Returns the same kind as the input. |
| `batch_map_replace(data, mapping)` | Replaces every element found in `mapping` in a single pass, across nested structures. Returns the same kind as the input. |

`src/scoring.py` runs the unit tests of every module. Each module contributes
an equal share of 100 points: `module score = pass rate x (100 / number of modules)`.
A module whose test file is missing scores 0.

`src/cli.py` provides the command-line commands described below.

## 4. Testing Methods

Unit tests live in `tests/`, one file per functional module, named
`tests/test_<module>.py` (for example `tests/test_compare_numbers.py`). Each
file uses the standard `unittest` framework and should cover normal, abnormal
and boundary scenarios.

Run the tests through the platform:

```bash
python -m src test
```

Or with the standard library directly:

```bash
python -m unittest discover -s tests -t .
```

## 5. Command-Line Usage

```bash
python -m src --help                 # list commands
python -m src info                   # platform and module information
python -m src test  --employee-id E001 --name "Alice"
python -m src score --employee-id E001 --name "Alice" --output report.json
python -m src run   --employee-id E001 --name "Alice" --min-score 60
```

| Command | Behaviour | Exit code |
| --- | --- | --- |
| `info` | Prints platform and module information. | `0` |
| `test` | Runs all unit tests and prints per-module results. | `0` if all tests pass, `1` otherwise |
| `score` | Runs tests, prints the score report, optionally writes JSON. | `0` if total score >= `--min-score`, `1` otherwise |
| `run` | Prints the function demo, then runs the same steps as `score`. | Same as `score` |

Options:

- `--employee-id` and `--name`: identify the submitter; they appear in the
  report and in the JSON output.
- `--output PATH`: writes a JSON report (platform, execution run, identity,
  module scores) to `PATH`.
- `--min-score VALUE`: pass threshold for `score` and `run` (default `60`).

The platform can also be executed as a script: `python src/cli.py run`.

## 6. FAQ

**Q: The score is lower than expected. Why?**
Check the per-module table. A module with `Total` equal to `0` has no test
file in `tests/` named `test_<module>.py`. A module with `Passed` lower than
`Total` has failing tests; run `python -m unittest tests/test_<module>.py -v`
to see details.

**Q: Why does `python -m src test` exit with code 1?**
At least one test failed, errored, was skipped, or a test file is missing.
This makes the command usable as a CI gate.

**Q: Can I use the platform in a CI pipeline?**
Yes. Use `python -m src run --employee-id ... --name ... --output report.json`
and rely on the exit code, or parse `report.json`.

**Q: Does `recursive_replace` modify my input?**
No. It always returns a new structure. Dict keys are never changed.

**Q: Which numeric types are accepted by `compare_numbers` and `create_adder`?**
Any real number (`int`, `float`, `fractions.Fraction`, ...). `bool` values are
rejected on purpose.

**Q: Python version errors when running?**
Make sure the `python` on your PATH is version 3.10 or newer.
