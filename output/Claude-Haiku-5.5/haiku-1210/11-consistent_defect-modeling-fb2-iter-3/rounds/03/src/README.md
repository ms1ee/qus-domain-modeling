# Localized Data Processing and Automated Testing Platform

## Environment Setup

- Python 3.10 or newer.
- Standard library only; no installation step is required.

## Module Description

- `src/utils.py` – Data Processing Module:
  - `compare_numbers(a, b)` returns -1 / 0 / 1.
  - `filter_data(data, condition)` keeps items for which `condition` is truthy.
    To drop items instead, pass a negated condition.
  - `create_adder(n)` returns a function `x -> x + n`.
  - `extract_unique(data)` returns elements occurring exactly once, in original order.
  - `recursive_replace(data, target, replacement)` replaces matching elements in nested lists, tuples and dict values.
  - `batch_map_replace(data, mapping)` maps elements using a dict; keys may be groups (list/tuple/set/frozenset) sharing one replacement.
- `src/scoring.py` – Test discovery, pass-rate calculation and score reporting.
- `src/cli.py` – Command-line interface and submission archiving.

## Testing Methods

Unit tests live in the `tests/` directory and are named `test_<module>.py`.
They are run with the platform itself or with `python -m unittest discover -s tests`.

## Command-Line Usage

```
python -m src                                   # demo, tests and scoring
python -m src --user-id E001 --name Alice test  # run tests
python -m src --user-id E001 --name Alice score # score report
python -m src demo                              # function demonstrations
python -m src --output-dir ./out score          # custom output directory
```

Exit code is 0 when everything passes (total score 100), otherwise 1.
Submissions are appended to `output/submissions.jsonl`; score reports are saved to `output/reports/`.

## FAQ

- **Why does `filter_data` keep items?** It returns the items that satisfy the condition. Negate the condition to drop them.
- **Why are my tuples in `batch_map_replace` treated as groups?** Tuple keys of a mapping are interpreted as element groups. Use a wrapper object if you need to map tuples themselves.
- **Why is my score below 100?** Run `python -m src test` to list failing test cases.
