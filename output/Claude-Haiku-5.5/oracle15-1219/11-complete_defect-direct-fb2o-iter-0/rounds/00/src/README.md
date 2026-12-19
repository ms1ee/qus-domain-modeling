# Data Processing and Automated Testing Platform

A standard-library-only Python 3.10 platform for common data processing
operations, automated testing, and local scoring. Everything runs from the
command line.

## Environment Setup

- Python 3.10 or newer. No third-party packages are required.

## Modules

- `src/utils.py`: data processing functions
  - `compare_numbers(a, b)`: returns -1, 0 or 1.
  - `filter_data(data, condition)`: keeps items where `condition(item)` is truthy.
  - `create_adder(n)`: returns a function `x -> x + n`.
  - `extract_unique(data)`: removes duplicates, keeping first-occurrence order.
  - `recursive_replace(data, target, replacement)`: replaces matching elements in nested lists, tuples and dict values.
  - `batch_map_replace(data, mapping)`: replaces elements using an `old -> new` dict.
- `src/score.py`: runs the tests in `tests/`, computes per-module pass rates and a total score (0-100), and archives a JSON report in `reports/`.
- `src/main.py`: command-line entry point.

## Testing

Run all unit tests:

```
python src/main.py test
```

## Command-Line Usage

Run the demonstration of all functions:

```
python src/main.py run --demo --user-id E001 --name Alice
```

Run a single operation:

```
python src/main.py run --op filter --data '[1,-2,3]' --args '{"op": ">", "value": 0}'
python src/main.py run --op add --data '[1,2]' --args '{"n": 10}'
python src/main.py run --op unique --data '[3,1,3]'
python src/main.py run --op replace --data '{"a": ["x"]}' --args '{"target": "x", "replacement": "y"}'
python src/main.py run --op map --data '["a","b"]' --args '{"mapping": {"a": "A"}}'
python src/main.py run --op compare --data '[1, 2]'
```

Score the project and archive the report with your identity:

```
python src/main.py score --user-id E001 --name Alice
```

Run demo, tests and scoring in one step (suitable for CI):

```
python src/main.py all --user-id E001 --name Alice
```

Exit code is 0 on success, 1 when tests fail, and 2 on invalid operation input.

## FAQ

- **Why is `bool` rejected by numeric functions?** In Python `True == 1`; the platform rejects booleans to avoid silent mistakes.
- **Are the input data modified?** No. All functions return new structures.
- **Where are reports stored?** In the `reports/` directory at the project root, as `report_<user-id>_<timestamp>.json`.
- **Score meaning?** The total score is the mean of module pass rates on a 0-100 scale.
