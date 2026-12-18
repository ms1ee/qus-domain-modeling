"""Command-line interface for the platform.

Usage (from the project root):
    python -m src [all|demo|test|score] [--employee-id ID] [--name NAME]
                  [--output PATH] [--no-archive]
"""

import argparse
import datetime
import os
import re
import sys
from typing import List, Optional

from . import PLATFORM_NAME, __version__
from . import scoring
from . import utils

COMMANDS = ("all", "demo", "test", "score")


def run_demo() -> None:
    """Print a demonstration of every data processing operation."""
    print("== Data Processing Demo ==")
    print("compare_numbers(3, 5)            ->", utils.compare_numbers(3, 5))
    print("filter_data([1,2,3,4], even)     ->",
          utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))
    add10 = utils.create_adder(10)
    print("create_adder(10)(5)              ->", add10(5))
    print("extract_unique([3,1,3,2,1])      ->", utils.extract_unique([3, 1, 3, 2, 1]))
    print("recursive_replace(nested, 'x', 'y') ->",
          utils.recursive_replace({"a": ["x", {"b": "x"}], "c": "z"}, "x", "y"))
    print("batch_map_replace(['cat','dog'], map) ->",
          utils.batch_map_replace(["cat", "dog"], {"cat": "feline", "dog": "canine"}))
    print()


def _safe_identifier(value: Optional[str]) -> str:
    """Make a string safe for use inside a file name."""
    if not value:
        return "anonymous"
    return re.sub(r"[^A-Za-z0-9_-]", "_", value.strip()) or "anonymous"


def _archive_report(report, args) -> Optional[str]:
    """Save the score report to disk unless archiving is disabled."""
    if args.no_archive:
        return None
    if args.output:
        path = args.output
    else:
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"score_{_safe_identifier(args.employee_id)}_{timestamp}.json"
        path = os.path.join(scoring.ROOT_DIR, "reports", filename)
    return scoring.save_report(report, path)


def _run_scoring(args) -> None:
    """Run tests silently, build the score report, print and archive it."""
    tests, result = scoring.execute_tests(verbosity=0)
    report = scoring.build_report(tests, result, args.employee_id, args.name)
    print(scoring.format_report(report))
    archived = _archive_report(report, args)
    if archived:
        print(f"Report archived to: {archived}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description=f"{PLATFORM_NAME} - run demos, unit tests and local scoring.",
    )
    parser.add_argument(
        "command",
        nargs="?",
        default="all",
        choices=COMMANDS,
        help="all: demo + tests + score (default); demo: show operations; "
             "test: run unit tests; score: run tests and print score report",
    )
    parser.add_argument("--employee-id", default=None,
                        help="employee ID used to identify the submission")
    parser.add_argument("--name", default=None,
                        help="user name used to identify the submission")
    parser.add_argument("--output", default=None,
                        help="path of the archived JSON score report")
    parser.add_argument("--no-archive", action="store_true",
                        help="do not archive the score report to disk")
    parser.add_argument("--version", action="version",
                        version=f"{PLATFORM_NAME} {__version__}")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.employee_id is not None:
        args.employee_id = args.employee_id.strip() or None
    if args.name is not None:
        args.name = args.name.strip() or None

    if args.command == "demo":
        run_demo()
        return 0

    if args.command == "test":
        _, result = scoring.execute_tests(verbosity=2, stream=sys.stdout)
        return 0 if result.wasSuccessful() else 1

    if args.command == "score":
        _run_scoring(args)
        return 0

    # command == "all"
    run_demo()
    tests, result = scoring.execute_tests(verbosity=2, stream=sys.stdout)
    print()
    report = scoring.build_report(tests, result, args.employee_id, args.name)
    print(scoring.format_report(report))
    archived = _archive_report(report, args)
    if archived:
        print(f"Report archived to: {archived}")
    return 0 if result.wasSuccessful() else 1
