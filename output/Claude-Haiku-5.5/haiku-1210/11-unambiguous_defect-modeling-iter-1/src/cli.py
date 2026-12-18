"""Command-line interface for the data processing platform."""

from __future__ import annotations

import argparse
import datetime as dt
import sys
from typing import List, Optional

from . import config
from . import utils
from .scoring import format_report, run_scoring, write_report_json


def run_demo() -> None:
    """Print a short demonstration of every data processing function."""
    print("Data processing demo")
    print("-" * 64)
    print("compare_numbers(3, 5)        ->", utils.compare_numbers(3, 5))
    print("compare_numbers(5, 5)        ->", utils.compare_numbers(5, 5))
    print("compare_numbers(7, 5)        ->", utils.compare_numbers(7, 5))
    print("filter_data([1,2,3,4], even) ->",
          utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))
    add_ten = utils.create_adder(10)
    print("create_adder(10)(5)          ->", add_ten(5))
    print("extract_unique([3,1,3,2,1])  ->", utils.extract_unique([3, 1, 3, 2, 1]))
    print("recursive_replace(nested)    ->",
          utils.recursive_replace({"a": [1, "x", {"b": "x"}]}, "x", "y"))
    print("batch_map_replace(list)      ->",
          utils.batch_map_replace(["cat", "dog", "bird"],
                                  {("cat", "dog"): "pet", "bird": "fowl"}))
    print("-" * 64)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description=(
            f"{config.PLATFORM_NAME} v{config.PLATFORM_VERSION}: run the demo, "
            "the unit tests and the local scoring script in one command."
        ),
    )
    parser.add_argument("--version", action="version",
                        version=f"{config.PLATFORM_NAME} {config.PLATFORM_VERSION}")
    parser.add_argument("--employee-id", dest="employee_id", default=None,
                        help="Employee ID of the submitter (use with --name).")
    parser.add_argument("--name", default=None,
                        help="Name of the submitter (use with --employee-id).")
    parser.add_argument("--no-demo", action="store_true",
                        help="Skip the data processing demo.")
    parser.add_argument("--no-tests", action="store_true",
                        help="Skip running the unit tests and scoring.")
    parser.add_argument("--report", default=None, metavar="PATH",
                        help="Save the score report as JSON to PATH.")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """Entry point. Returns 0 if all tests pass, 1 otherwise."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if bool(args.employee_id) != bool(args.name):
        parser.error("--employee-id and --name must be provided together")

    identity = None
    if args.employee_id:
        identity = {"employeeId": args.employee_id, "name": args.name}

    raw_args = argv if argv is not None else sys.argv[1:]
    command_line = " ".join([config.COMMAND_NAME] + list(raw_args))

    print(f"{config.PLATFORM_NAME} v{config.PLATFORM_VERSION}")
    print(f"Started at: {dt.datetime.now().isoformat(timespec='seconds')}")
    if identity:
        print(f"Submitter: {identity['name']} (employee ID: {identity['employeeId']})")
    print(f"Command: {command_line}")
    print()

    if not args.no_demo:
        run_demo()
        print()

    if args.no_tests:
        return 0

    report = run_scoring(identity=identity, command_line=command_line)
    print(format_report(report))

    if args.report:
        path = write_report_json(report, args.report)
        print(f"Report saved to: {path}")

    return 0 if report.all_passed else 1
