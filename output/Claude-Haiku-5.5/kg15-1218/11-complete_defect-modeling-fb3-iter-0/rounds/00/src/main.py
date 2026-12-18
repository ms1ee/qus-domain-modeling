"""Command-line entry point of the platform.

Usage (from the project root):
    python -m src.main [--employee-id ID] [--name NAME] demo
    python -m src.main [--employee-id ID] [--name NAME] test
    python -m src.main [--employee-id ID] [--name NAME] score
    python -m src.main [--employee-id ID] [--name NAME] all
"""

import argparse
import datetime
import json
import os
import sys
import uuid

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from src import scoring  # noqa: E402
from src import utils  # noqa: E402

TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")
RESULTS_DIR = os.path.join(PROJECT_ROOT, "results")
EXECUTION_LOG = "executions.jsonl"


def record_execution(command, employee_id, name, output_dir):
    """Append a CommandExecution record (with the submitting user) to a log file."""
    os.makedirs(output_dir, exist_ok=True)
    record = {
        "executionId": uuid.uuid4().hex,
        "command": command,
        "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
        "employeeId": employee_id or "",
        "name": name or "",
    }
    with open(os.path.join(output_dir, EXECUTION_LOG), "a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record


def run_demo():
    """Print example results of every data processing function."""
    print("Data processing demo")
    print("-" * 40)
    print("compare_numbers(3, 5)          ->", utils.compare_numbers(3, 5))
    print("compare_numbers(5, 5)          ->", utils.compare_numbers(5, 5))
    print("compare_numbers(7.5, 2)        ->", utils.compare_numbers(7.5, 2))
    evens = utils.filter_data(range(10), lambda x: x % 2 == 0)
    print("filter_data(0..9, even)        ->", evens)
    add_five = utils.create_adder(5)
    print("create_adder(5)(10)            ->", add_five(10))
    print("extract_unique([3,1,3,2,1])    ->", utils.extract_unique([3, 1, 3, 2, 1]))
    nested = {"a": [1, 2, {"b": 2}], "c": 3}
    print("recursive_replace(nested,2,20) ->",
          utils.recursive_replace(nested, 2, 20))
    print("batch_map_replace(['x','y'])   ->",
          utils.batch_map_replace(["x", "y", "z"], {"x": "X", "y": "Y"}))
    return 0


def run_test_command():
    """Run the unit tests and return 0 on success, 1 otherwise."""
    result = scoring.run_tests(TESTS_DIR, stream=sys.stdout, verbosity=2)
    return 0 if result.wasSuccessful() else 1


def run_score_command(employee_id, name, output_dir):
    """Run the scoring script, print the report, and return 0."""
    report = scoring.build_report(employee_id, name, TESTS_DIR, output_dir)
    print(scoring.format_report(report))
    return 0


def build_parser():
    parser = argparse.ArgumentParser(
        prog="python -m src.main",
        description="Data processing and automated testing platform.",
    )
    parser.add_argument("--employee-id", dest="employee_id", default="",
                        help="Employee ID of the submitter")
    parser.add_argument("--name", default="",
                        help="Name of the submitter")
    parser.add_argument("--output-dir", dest="output_dir", default=RESULTS_DIR,
                        help="Directory where reports and logs are written")
    parser.add_argument("command", choices=["demo", "test", "score", "all"],
                        help="demo: show functions; test: run unit tests; "
                             "score: run scoring; all: demo + test + score")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    record_execution(args.command, args.employee_id, args.name, args.output_dir)

    exit_code = 0
    if args.command in ("demo", "all"):
        exit_code |= run_demo()
    if args.command in ("test", "all"):
        exit_code |= run_test_command()
    if args.command in ("score", "all"):
        exit_code |= run_score_command(args.employee_id, args.name, args.output_dir)
    return 1 if exit_code else 0


if __name__ == "__main__":
    sys.exit(main())
