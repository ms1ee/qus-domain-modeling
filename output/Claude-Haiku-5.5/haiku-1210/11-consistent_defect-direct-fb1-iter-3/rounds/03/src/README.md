# Data Processing & Automated Testing Platform

A standard-library-only Python 3.10 platform for common data processing
operations, automated unit testing, and local score feedback. It runs entirely
from the command line, so it can be integrated into CI/CD or data pipelines.

## Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

Run commands from the project root, the directory that contains `src/` and `tests/`.

## Module Description

`src/utils.py` provides:

| Function | Description |
| --- | --- |
| `compare_numbers(a, b)` | Returns -1, 0 or 1 for real numbers. |
| `filter_data(data, condition)` | Returns the items for which `condition(item)` is truthy. |
| `create_adder(n)` | Returns a function `x -> x + n`. |
| `extract_unique(data)` | Returns elements occurring exactly once, in original order. |
| `recursive_replace(data, target, replacement)` | Replaces `target` at every nesting level. Lists, tuples and dict values are processed; dict keys are kept. |
| `batch_map_replace(data, mapping)` | Applies a `{old: new}` dict (or `(old, new)` pairs) in one pass. |

`src/scorer.py` runs every `tests/test_<module>.py` file, computes the pass rate
per module, and computes the total score as the mean of the module scores.

`src/main.py` is the command-line entry point.

## Testing Methods

Each module's unit tests live in `tests/` and cover normal, abnormal and
boundary cases. To run only the tests:

```
python src/main.py test
```

## Command-Line Usage

```
python src/main.py                                  # demo + tests + score
python src/main.py demo                             # show example outputs
python src/main.py test                             # run unit tests
python src/main.py score --name "Alice" --id E1001  # score and archive report
```

Reports are written to `reports/` with the identity and name in the file name.
The command exits with status 0 when the tests pass and 1 otherwise.

## FAQ

**Q: The scorer reports "No test modules found."**
A: Make sure the tests are in `tests/` and named `test_<module>.py`.

**Q: `filter_data` keeps the wrong items.**
A: `filter_data` keeps items where the condition is truthy. To drop matching
items, negate the condition, for example `lambda x: not is_bad(x)`.

**Q: Can `recursive_replace` replace a list or dict target?**
A: No. Containers are always traversed, so only scalar leaf values are matched.

**Q: What input does `batch_map_replace` accept?**
A: A dict `{old: new}`, or an iterable of `(old, new)` pairs. Replacement values
are not mapped again within the same call.

**Q: `compare_numbers` raised an error.**
A: Both arguments must be real numbers (booleans are rejected), and NaN is not allowed.
