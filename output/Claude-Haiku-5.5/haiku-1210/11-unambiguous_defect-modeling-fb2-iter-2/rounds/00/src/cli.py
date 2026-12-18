"""Command-line interface for the platform.

Usage (from the project root):
    python -m src --employee-id E001 --name "Alice" --output reports/score.json
    python -m src --demo
"""

from __future__ import annotations

import argparse
import sys
from typing import List, Optional

from src import utils
from src.scoring import (
    User,
    build_submission,
    format_report,
    run_unit_tests,
    save_report,
)


def build_parser() -> argparse.ArgumentParser:
    """Create the argument parser."""
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description="Run the data processing functions, unit tests and local scoring.",
    )
    parser.add_argument("--employee-id", dest="employee_id", default=None,
                        help="Employee ID used to identify the submission.")
    parser.add_argument("--name", default=None,
                        help="Name of the submitter.")
    parser.add_argument("--tests-dir", dest="tests_dir", default=None,
                        help="Directory containing the unit tests (default: tests/).")
    parser.add_argument("--output", default=None,
                        help="Optional path of a JSON file to archive the score report.")
    parser.add_argument("--demo", action="store_true",
                        help="Print example outputs of every data processing function first.")
    parser.add_argument("--strict", action="store_true",
                        help="Return exit code 1 if any unit test fails.")
    return parser


def run_demo() -> None:
    """Print example results of each data processing function."""
    print("Demo of data processing functions")
    print("-" * 60)
    print(f"compare_numbers(3, 7)          -> {utils.compare_numbers(3, 7)}")
    print(f"compare_numbers(7, 7)          -> {utils.compare_numbers(7, 7)}")
    print(f"compare_numbers(9, 2.5)        -> {utils.compare_numbers(9, 2.5)}")
    print(f"filter_data([1..6], even)      -> {utils.filter_data(range(1, 7), lambda x: x % 2 == 0)}")
    print(f"create_adder(5)(10)            -> {utils.create_adder(5)(10)}")
    print(f"extract_unique([3,1,3,2,1])    -> {utils.extract_unique([3, 1, 3, 2, 1])}")
    print(f"recursive_replace(nested)      -> "
          f"{utils.recursive_replace({'a': [1, 'x', {'b': 'x'}]}, 'x', 'y')}")
    print(f"batch_map_replace(list, map)   -> "
          f"{utils.batch_map_replace(['cat', 'dog', 'fish'], {'cat': 'CAT', 'dog': 'DOG'})}")
    print("-" * 60)


def main(argv: Optional[List[str]] = None) -> int:
    """Entry point. Returns the process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.demo:
        run_demo()

    user = None
    if args.employee_id or args.name:
        user = User(employee_id=args.employee_id or "", name=args.name or "")

    outcomes = run_unit_tests(args.tests_dir)
    submission = build_submission(outcomes, user=user)
    print(format_report(submission))

    if args.output:
        path = save_report(submission, args.output)
        print(f"Score report archived to: {path}")

    has_failures = any(not t.passed for t in outcomes)
    if args.strict and has_failures:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
