# Localized Data Processing and Automated Testing Platform

A local, standard-library-only platform for common data processing operations
and automated verification of their correctness. It runs entirely from the
command line, so it can be integrated into CI/CD pipelines or data pipeline
scripts.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

Run every command from the project root (the directory that contains `src/`
and `tests/`):

```bash
cd <project-root>
python --version   # must report 3.10+
```

## 2. Project Layout

```
src/
  __init__.py              package marker
  __main__.py              enables `python -m src`
  main.py                  command-line entry point
  cli.py                   argument parsing and command dispatch
  scoring.py               local scoring script (pass rates, scores, reports)
  platform_info.py         platform metadata and functional module catalogue
  utils/
    __init__.py            public API of the data processing module
    _common.py             shared validation helpers
    comparator.py          compare_numbers
    conditional_filter.py  filter_data
    dynamic_adder.py       create_adder
    unique_extractor.py    extract_unique
    recursive_replacer.py  recursive_replace
    batch_mapper.py        batch_map_replace
  README.md                this document
tests/                     unit tests (one test_<module>.py per functional module)
reports/                   generated score reports and execution log (created on demand)
```

## 3. Functional Modules

| Module | Function | Behaviour |
| --- | --- | --- |
| Numeric Comparator | `compare_numbers(a, b)` | Returns `-1`, `0` or `1`. Rejects non-numbers, booleans and NaN with `TypeError` / `ValueError`. |
| Conditional Filter | `filter_data(data, condition)` | Returns a new list with the items for which `condition(item)` is truthy. To drop items that match a rule, pass the negated predicate, e.g. `filter_data(rows, lambda r: not is_noise(r))`. |
| Dynamic Adder Generator | `create_adder(n)` | Returns a function `f(x) == x + n`. |
| Unique List Extractor | `extract_unique(data)` | Returns elements that occur exactly once, in original order. Works for unhashable elements too. |
| Recursive Replacer | `recursive_replace(data, target, replacement)` | Replaces every leaf equal to `target` in nested lists, tuples and dict values. Returns the same kind of structure; the input is not modified. |
| Batch Mapper & Replacer | `batch_map_replace(data, mapping)` | Applies an `old -> new` mapping to every leaf in one pass (no chained replacement). `mapping` must be a dict. |

All functions accept a single value, a list, or (for the two replacement
functions) a dict whose values are processed, and return the same kind.

Example:

```python
from src.utils import compare_numbers, filter_data, create_adder, extract_unique
from src.utils import recursive_replace, batch_map_replace

compare_numbers(3, 7)                              # -1
filter_data([1, 2, 3, 4], lambda x: x % 2 == 0)    # [2, 4]
create_adder(10)(5)                                # 15
extract_unique(["a", "b", "a", "c"])               # ['b', 'c']
recursive_replace({"k": ["x", "x"]}, "x", "y")     # {'k': ['y', 'y']}
batch_map_replace(["red", "blue"], {"red": "R"})   # ['R', 'blue']
```

## 4. Testing Methods

Unit tests live in `tests/`, one file per functional module, named
`tests/test_<module>.py` (for example `tests/test_numeric_comparator.py`,
`tests/test_batch_mapper.py`). Each file should cover normal, abnormal and
boundary scenarios.

Run the unit tests directly with the standard library runner:

```bash
python -m unittest discover -s tests -t . -v
```

The scoring script runs each module's tests separately, computes a pass rate
per module (`passed / total`), a module score (`pass_rate * 100`), and a total
score (the equal-weighted average of module scores, 0–100).

## 5. Command-Line Usage

The entry point is `python -m src.main` (equivalently `python -m src`).

```bash
python -m src.main [COMMAND] [--employee-id ID] [--name NAME] [--output-dir DIR]
```

| Command | Purpose |
| --- | --- |
| `all` (default) | Print the function demo, run all tests, print scores and archive a report. |
| `demo` | Print examples of every data processing function. |
| `test` | Run all unit tests and print pass rates and scores (no archive). |
| `score` | Run all unit tests and archive an identity-tagged JSON report. |

Options:

- `--employee-id ID` – employee ID of the submitter (default `unknown`).
- `--name NAME` – name of the submitter (default `anonymous`).
- `--output-dir DIR` – where reports and the log are written (default `reports/`).
- `--version` – print the platform version.
- `-h, --help` – show help.

Examples:

```bash
python -m src.main                                  # run everything
python -m src.main score --employee-id E1001 --name "Alice"
python -m src.main test && echo "all modules passed"
```

Exit codes: `0` when every module's tests pass; `1` when any test fails, errors
or is missing (useful for CI gating).

### Outputs

- `reports/report_<submissionId>.json` – archived report containing the
  platform version, user identity (`employeeId`, `name`), submission id and
  timestamp, execution id, command, scoring script version, and the score
  report (`totalScore`, `generatedAt`, per-module `passRate` and `score`).
- `reports/execution_log.jsonl` – one JSON line per run, appended for auditing.

## 6. Documentation

This `src/README.md` is the operating guide for the platform. The project root
may also carry a short README pointing here.

## 7. FAQ

**Q: `ModuleNotFoundError: No module named 'src'`.**
Run the commands from the project root, not from inside `src/`.

**Q: Why does `filter_data` keep matching items instead of dropping them?**
The function retains items whose condition is true. To drop matching items,
negate the condition, as shown in section 3.

**Q: A module shows `error` in the report.**
The module's test file is missing or failed to import, or a test failed. The
error line is the last line of the first traceback. Run
`python -m unittest tests.test_<module> -v` for the full output.

**Q: Why is `True` not accepted as a number?**
Booleans are rejected by the numeric functions to avoid silent mistakes
(`True` would otherwise be treated as `1`).

**Q: Does `batch_map_replace` replace values produced by an earlier replacement?**
No. The mapping is applied once per element, so replacement values are never
mapped again.

**Q: Where do reports go, and can I change it?**
Use `--output-dir`. The default is `reports/` at the project root.

**Q: Can I use it in CI?**
Yes. Use `python -m src.main test` and check the exit code, or use
`python -m src.main score` to archive per-submission reports as build artifacts.
