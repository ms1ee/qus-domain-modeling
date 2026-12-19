# Data Processing and Automated Testing Platform

A local, standard-library-only Python platform for common data processing
operations and automated verification of their correctness. It is fully
driven by the command line, so it can be integrated into CI/CD pipelines or
data pipeline scripts.

## 1. Environment Setup

- Python 3.10 or newer.
- No third-party packages are required.

Check your interpreter:

```bash
python --version
```

## 2. Project Layout

```
project-root/
├── src/
│   ├── README.md      # this document
│   ├── utils.py       # data processing module
│   ├── score.py       # local scoring script
│   └── main.py        # command-line entry point
├── tests/             # unit tests (test_*.py), managed uniformly here
└── reports/           # JSON score reports (created automatically)
```

## 3. Module Description

`utils` (in `src/utils.py`) provides:

| Function | Description | Returns |
|---|---|---|
| `compare_numbers(a, b)` | Numeric comparison. | `-1`, `0` or `1` |
| `filter_data(data, condition)` | Keeps items for which `condition(item)` is truthy. | `list` |
| `create_adder(n)` | Builds a function `x -> x + n`. | callable |
| `extract_unique(data)` | Removes duplicates, keeping first occurrence order. | `list` |
| `recursive_replace(data, target, replacement)` | Replaces `target` in nested lists, tuples and dict values. | same kind as `data` |
| `batch_map_replace(data, mapping)` | Maps many elements at once via a dict (single pass). | same kind as `data` |

Invalid inputs raise `TypeError` (or `ValueError` for NaN numbers).

`score` (in `src/score.py`) discovers the tests in `tests/`, computes the pass
rate of each functional module, prints a detailed table and a total score
(0–100, each module weighted equally), and saves a JSON report.

`main` (in `src/main.py`) is the command-line entry point.

## 4. Testing Methods

Run everything (demo, tests and scoring) with one command:

```bash
python src/main.py
```

Run only the unit tests with verbose output:

```bash
python src/main.py test
```

Run the local score feedback only:

```bash
python src/score.py --user-id E1001 --name "Alice"
```

## 5. Command-Line Usage

```
python src/main.py [command] [--user-id ID] [--name NAME] [--output-dir DIR]
```

- `command`: `all` (default), `demo`, `test` or `score`.
- `--user-id`: employee ID or other identifier, used for result archiving.
- `--name`: user name, shown in the report.
- `--output-dir`: directory for JSON reports (default `reports/`). Pass an
  empty string to disable saving.

Exit code is `0` when everything succeeds and `1` otherwise, which makes the
tool suitable for CI gates.

Examples:

```bash
python src/main.py demo
python src/main.py score --user-id E1001 --name "Alice" --output-dir ""
python src/main.py all --user-id E1001 --name "Alice"
```

## 6. FAQ

**Q: Why does `import utils` work from the test files?**
The `score` module adds `src/` to `sys.path` before discovering tests, so tests
can import `utils` directly.

**Q: My module shows a score of 0 with "Import" in the name.**
A test file failed to import. Run `python src/main.py test` to see the
traceback.

**Q: Where are the reports stored?**
In `reports/` at the project root as `score_<user-id>_<timestamp>.json`,
unless `--output-dir` is changed.

**Q: Does `extract_unique` treat `1`, `1.0` and `True` as the same?**
Yes, because they are equal and hash identically in Python.

**Q: Does `recursive_replace` modify my input?**
No. It always returns a new structure; dict keys are never replaced.

**Q: The command returns exit code 1 even though tests pass.**
The `all` and `score` commands also require a total score of 100. Check the
score table for modules with failing or skipped tests.
