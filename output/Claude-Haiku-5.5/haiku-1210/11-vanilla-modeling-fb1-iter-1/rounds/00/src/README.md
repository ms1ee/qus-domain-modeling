# Localized Data Processing and Automated Testing Platform

A standard-library-only Python 3.10 platform for running common data processing
operations locally and verifying them with automated unit tests. It is fully
driven from the command line, so it can be integrated into CI/CD or data
pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

```bash
python --version   # should print Python 3.10.x or newer
```

## 2. Project Layout

```
project-root/
├── src/
│   ├── main.py      # command-line entry point
│   ├── score.py     # local scoring and report generation
│   ├── utils.py     # data processing module
│   └── README.md    # this document
└── tests/           # unit tests (test_<module>.py per module)
```

## 3. Module Description

`src/utils.py` provides:

| Function | Description |
|----------|-------------|
| `compare_numbers(a, b)` | Returns -1, 0 or 1 for numeric comparison. |
| `filter_data(data, condition)` | Returns the items for which `condition(item)` is truthy. |
| `create_adder(n)` | Returns a function `add(x)` that computes `x + n`. |
| `extract_unique(data)` | Returns unique elements in order of first occurrence. |
| `recursive_replace(data, target, replacement)` | Replaces matching values in nested lists, tuples and dict values. |
| `batch_map_replace(data, mapping)` | Replaces values according to a `{old: new}` mapping in one pass. |

Container arguments (list, tuple, dict) are returned as the same kind of
structure. For dicts only the values are processed.

## 4. Testing Methods

Unit tests live in `tests/` and cover normal, abnormal and boundary cases.
Each module has its own file named `test_<module>.py`.

Run all tests:

```bash
python src/main.py test
```

## 5. Command-Line Usage

All commands accept optional identity markers:

- `--employee-id <ID>`: employee identifier of the submitter.
- `--name <NAME>`: name of the submitter.

Commands:

| Command | Purpose |
|---------|---------|
| `demo` | Runs every processing function with sample data. |
| `test` | Runs all automated unit tests. Exit code 1 on failure. |
| `score [--output FILE]` | Computes pass rates and scores; optionally saves JSON. |
| `all [--output FILE]` | Runs demo, tests and scoring in one command. |

Examples:

```bash
python src/main.py all --employee-id E001 --name Alice
python src/main.py score --employee-id E001 --name Alice --output reports/score.json
```

## 6. Scoring

For each module, the score tool runs `tests/test_<module>.py` and computes:

- `passRate` = passed tests / total tests
- `score` = passRate × 100

The `totalScore` is the average of all module scores (0–100). A missing test
file, or a module with no collected tests, scores 0.

## 7. FAQ

**Q: The tests cannot import `utils`.**
A: Run the tests through `python src/main.py test`, which places `src/` on
`sys.path`. The scorer does this automatically as well.

**Q: My score is lower than expected.**
A: Run `python src/main.py test` to see which tests fail and why.

**Q: Does the platform need a GUI?**
A: No. All features are available from the command line.

**Q: Why does `recursive_replace` not replace a list equal to the target?**
A: Containers are traversed, and only scalar values are replaced. Pass
scalar values as the target to replace them.

**Q: Why are `True` and `1` treated as different values?**
A: Replacement matching distinguishes booleans from integers to avoid
accidental replacements.
