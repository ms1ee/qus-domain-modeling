# Data Processing & Automated Testing Platform

## Environment Setup

- Python 3.10 or newer. No third-party packages are required (standard library only).

## Project Layout

```
src/
  main.py          Command-line entry point
  scoring.py       Local score feedback and report generation
  utils/           Data processing modules
tests/             Unit tests (one file per module, e.g. test_comparator.py)
```

## Modules

- `utils.compare_numbers(a, b)`: returns -1/0/1 for real numbers.
- `utils.filter_data(data, condition)`: returns the items for which `condition` is truthy.
- `utils.create_adder(n)`: returns a function `x -> x + n`.
- `utils.extract_unique(data)`: returns items occurring exactly once, in original order.
- `utils.recursive_replace(data, target, replacement)`: replaces `target` in nested lists, tuples and dict values.
- `utils.batch_map_replace(data, mapping)`: maps elements using a dictionary, in one pass.

## Testing

Run all unit tests:

```
python src/main.py test
```

## Command-Line Usage

```
python src/main.py demo  [--user-id ID] [--name NAME]
python src/main.py test  [--user-id ID] [--name NAME]
python src/main.py score [--user-id ID] [--name NAME] [--output reports/score.json]
python src/main.py run   [--user-id ID] [--name NAME]
```

- `demo` prints examples of every function.
- `test` runs all unit tests.
- `score` runs tests per module, prints pass rates and a total score (0-100), and optionally saves a JSON report.
- `run` executes the demo and then all tests.
- `--user-id` and `--name` identify the submitter and are recorded in score reports.

Exit code is `0` on success and `1` when any test fails, which makes the tool usable in CI pipelines.

## FAQ

**Why is `filter_data` keeping items I expected to be dropped?**
`filter_data` keeps items for which the condition returns a truthy value. To drop matching items, negate the condition, e.g. `lambda x: not is_noise(x)`.

**Why does `compare_numbers` reject booleans?**
Booleans are a subclass of `int` in Python; they are rejected to avoid accidental misuse.

**A module shows status `missing` in the score report.**
Create the corresponding `tests/test_<module>.py` file.
