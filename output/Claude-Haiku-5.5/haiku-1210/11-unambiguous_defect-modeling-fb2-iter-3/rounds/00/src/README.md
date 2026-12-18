# Data Processing & Automated Testing Platform

A localized, standard-library-only Python 3.10 platform for common data
processing operations, automated unit testing, and local score feedback.
Everything runs from the command line, so it can be wired into CI/CD or
data pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

Run all commands from the project root (the directory that contains `src/` and `tests/`).

## 2. Module Description

| Path | Purpose |
| --- | --- |
| `src/utils.py` | Data processing module |
| `src/scoring.py` | Runs unit tests, computes module pass rates and total score, renders reports |
| `src/cli.py` | Command-line interface |
| `src/__main__.py` | Enables `python -m src` |
| `src/__init__.py` | Platform name and version |

### Data processing functions (`src/utils.py`)

- `compare_numbers(a, b)` returns `-1`, `0` or `1`. Raises `TypeError` for non-numeric input.
- `filter_data(data, condition)` returns the items for which `condition(item)` is truthy.
- `create_adder(n)` returns a function `adder(x)` that computes `x + n`.
- `extract_unique(data)` returns unique elements in first-occurrence order.
- `recursive_replace(data, target, replacement)` replaces `target` in nested lists, tuples and dict values. It returns the same kind of structure.
- `batch_map_replace(data, mapping)` maps every matching element through a dict `{old: new}` in one pass. It returns the same kind of structure.

## 3. Testing Methods

Unit tests live in the `tests/` directory and use `unittest`. Each functional module should have its own test file covering normal, abnormal and boundary cases.

Run the tests only:

```
python -m src test
python -m src test -v
```

Equivalent direct command:

```
python -m unittest discover -s tests -t tests
```

## 4. Scoring and Feedback

`score` and `run` execute the tests, compute the pass rate of each module, and
calculate the total score as the average of module scores (0–100).

```
python -m src score --employee-id E001 --name "Alice"
python -m src score --employee-id E001 --name "Alice" --format json --output reports/E001.json
```

## 5. Command-Line Usage

| Command | Description |
| --- | --- |
| `python -m src test [-v]` | Run all unit tests |
| `python -m src score [--employee-id ID] [--name NAME] [--format text\|json] [--output PATH]` | Compute and print the score report |
| `python -m src run [...same options...] [-v]` | Run tests, then print the score report; exit code is `1` if any test fails |
| `python -m src process --op OP ...` | Apply a processing operation to JSON input |

Examples:

```
python -m src process --op compare --a 3 --b 5
python -m src process --op unique --data "[1, 2, 2, 3, 1]"
python -m src process --op add --n 10 --data "[1, 2, 3]"
python -m src process --op filter --gt 2 --data "[1, 2, 3, 4]"
python -m src process --op replace --target 0 --replacement null --data "{\"a\": 0, \"b\": [0, 1]}"
python -m src process --op map --mapping "{\"red\": \"rouge\"}" --data "[\"red\", \"blue\"]"
```

Identity options (`--employee-id`, `--name`) are recorded in every report,
which makes results easy to archive and attribute.

## 6. FAQ

**Q: The test command says "No tests found".**
A: Make sure `tests/` exists in the project root and contains files named `test*.py`.

**Q: Why does `process` exit with code 2?**
A: The input was missing or was not valid JSON, or the value had the wrong type for the operation. The error message is printed to stderr.

**Q: Can I run the platform without installing anything?**
A: Yes. Only the Python 3.10+ standard library is used.

**Q: How is the total score calculated?**
A: Each module's score is its pass rate multiplied by 100. The total score is the mean of all module scores.

**Q: Why does `run` return a non-zero exit code?**
A: At least one unit test failed or errored. This makes `run` suitable for CI gates.
