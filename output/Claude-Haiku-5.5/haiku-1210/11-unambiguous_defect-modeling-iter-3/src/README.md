# Local Data Processing and Automated Testing Platform

A standard-library-only Python 3.10 platform for common data processing
operations, automated unit testing, and local score feedback. Everything runs
from the command line, so it can be used in CI/CD or data pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

Clone or copy the project so the layout looks like this:

```
project-root/
  src/            # source code (this directory)
  tests/          # unit tests (test_*.py)
  submissions/    # archived score reports (created automatically)
```

Run all commands from the project root.

## 2. Module Description

All processing functions live in the top-level `utils` package under `src/utils/`.

| Function | Purpose |
| --- | --- |
| `compare_numbers(a, b)` | Returns `-1`, `0` or `1`. Rejects non-numeric values, bool and NaN. |
| `filter_data(data, condition)` | Returns a new list with the items for which `condition(item)` is truthy. |
| `create_adder(n)` | Returns a function `add(x)` that computes `x + n`. |
| `extract_unique(data)` | Returns unique elements in first-seen order. Works with unhashable items. |
| `recursive_replace(data, target, replacement)` | Replaces `target` inside nested lists, tuples and dict values. Returns the same kind as the input. |
| `batch_map_replace(data, mapping)` | Maps elements of a list, tuple, dict values or a single value using a dict, in one pass. |

Supporting packages:

- `src/dataplatform/` describes the platform and its modules (`build_platform()`).
- `src/scoring/score.py` is the local scoring script.
- `src/cli.py` is the command-line entry point.

## 3. Testing Methods

Unit tests are standard `unittest` modules placed in `tests/` and named
`test_<module>.py` (for example, `tests/test_utils.py`). Each module should
cover normal, abnormal and boundary scenarios. Test method names containing
`boundary`, `invalid`, `error`, `raise` or similar words are classified
automatically in the score report.

Run the tests directly with:

```
python -m unittest discover -s tests -t tests
```

## 4. Command-Line Usage

```
python src/cli.py info                                   # show platform modules and functions
python src/cli.py demo                                   # print example outputs
python src/cli.py test                                   # run all unit tests (exit 1 on failure)
python src/cli.py score --employee-id E001 --name "Alice"  # run tests, compute score, archive report
python src/cli.py run --employee-id E001 --name "Alice"    # demo + tests + scoring in one command
```

Options:

- `--employee-id` and `--name` must be given together. They identify the
  submitter and are stored in the archived report.
- `--no-archive` skips writing the JSON report to `submissions/`.

Scoring is computed per module: `passRate = passed cases / total cases`, and
`score = passRate * 100`. The total score is the average of all module scores.

You can also run the scoring script directly:

```
python src/scoring/score.py --employee-id E001 --name "Alice"
```

## 5. FAQ

**Q: Why does `python src/cli.py test` report zero tests?**
A: No test files exist in `tests/` yet. Add `tests/test_utils.py` with
`unittest.TestCase` classes.

**Q: Why does `score` fail with "both --employee-id and --name must be provided"?**
A: Identity is optional, but if you give one of the two values you must give
the other too.

**Q: Where are the archived reports stored?**
A: In `submissions/` at the project root, as `<employeeId>_<timestamp>.json`.
Reports without identity are stored as `anonymous_<timestamp>.json`.

**Q: Why does `compare_numbers` reject `True` or `False`?**
A: Booleans are a subclass of `int` in Python. Rejecting them prevents
accidental comparisons in numeric pipelines.

**Q: Does `recursive_replace` modify my input?**
A: No. It returns a new structure and leaves the input unchanged.

**Q: Why is my module shown as 0 score even though tests exist?**
A: The module's test file must be named `test_<module>.py`, and the file must
import without errors. Import failures are recorded as failed cases.

**Q: Does the platform need any third-party packages?**
A: No. It uses only the Python 3.10 standard library.
