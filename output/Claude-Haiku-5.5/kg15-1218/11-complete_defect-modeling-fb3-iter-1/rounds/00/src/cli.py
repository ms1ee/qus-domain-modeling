"""Command-line interface of the platform.

Usage examples::

    python -m src test
    python -m src score --employee-id E1001 --name "Alice" --output reports/alice.json
    python -m src demo
    python -m src info
"""

from __future__ import annotations

import argparse
import os
import sys
from typing import List, Optional

if __package__ in (None, ""):
    # Allow ``python src/cli.py`` by making the project root importable.
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src import PLATFORM_NAME, __version__  # noqa: E402
from src import scoring  # noqa: E402
from src import utils  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description=f"{PLATFORM_NAME} - data processing and automated testing.",
    )
    parser.add_argument(
        "--version", action="version", version=f"{PLATFORM_NAME} {__version__}"
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    test_parser = subparsers.add_parser("test", help="Run all unit tests")
    test_parser.add_argument(
        "-v", "--verbose", action="store_true", help="Show every test result"
    )

    score_parser = subparsers.add_parser(
        "score", help="Run all tests and produce a score report"
    )
    score_parser.add_argument("--employee-id", default=None, help="Employee ID")
    score_parser.add_argument("--name", default=None, help="Submitter name")
    score_parser.add_argument(
        "--output", default=None, help="Path of the JSON report to write"
    )
    score_parser.add_argument(
        "-v", "--verbose", action="store_true", help="Show test runner output"
    )

    subparsers.add_parser("demo", help="Run every processing function on sample data")
    subparsers.add_parser("info", help="Show platform and module information")
    return parser


def cmd_test(verbose: bool) -> int:
    result = scoring.run_test_suite(
        stream=sys.stdout, verbosity=2 if verbose else 1
    )
    if result.testsRun == 0:
        print("No tests were discovered.")
        return 1
    return 0 if result.wasSuccessful() else 1


def cmd_score(employee_id: Optional[str], name: Optional[str],
              output: Optional[str], verbose: bool) -> int:
    stream = sys.stdout if verbose else None
    report = scoring.generate_score_report(
        employee_id=employee_id, name=name, stream=stream, verbosity=1 if verbose else 0
    )
    print(scoring.format_report(report))
    if output:
        scoring.save_report(report, output)
        print(f"JSON report written to: {output}")
    return 0 if report.tests_run > 0 and report.tests_passed == report.tests_run else 1


def cmd_demo() -> int:
    print("Numeric comparator:")
    print("  compare_numbers(3, 5) =", utils.compare_numbers(3, 5))
    print("  compare_numbers(5, 5) =", utils.compare_numbers(5, 5))
    print("  compare_numbers(7, 5) =", utils.compare_numbers(7, 5))

    print("Conditional filter:")
    print("  filter_data([1, -2, 3, -4], lambda x: x > 0) =",
          utils.filter_data([1, -2, 3, -4], lambda x: x > 0))

    print("Dynamic adder generator:")
    add10 = utils.create_adder(10)
    print("  create_adder(10)(5) =", add10(5))

    print("Unique list extractor:")
    print("  extract_unique([3, 1, 3, 2, 1]) =", utils.extract_unique([3, 1, 3, 2, 1]))

    print("Recursive replacer:")
    nested = {"a": [1, 2, {"b": 2}], "c": (2, 3)}
    print("  recursive_replace(nested, 2, 20) =",
          utils.recursive_replace(nested, 2, 20))

    print("Batch mapper & replacer:")
    print("  batch_map_replace(['red', 'green', 'blue'], {'red': 'R', 'green': 'G'}) =",
          utils.batch_map_replace(["red", "green", "blue"], {"red": "R", "green": "G"}))
    return 0


def cmd_info() -> int:
    print(f"Name    : {PLATFORM_NAME}")
    print(f"Version : {__version__}")
    print("Data processing module functions:")
    for item in ("compare_numbers", "filter_data", "create_adder",
                 "extract_unique", "recursive_replace", "batch_map_replace"):
        print(f"  - src.utils.{item}")
    print(f"Tests directory: {scoring.TESTS_DIR}")
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "test":
        return cmd_test(args.verbose)
    if args.command == "score":
        return cmd_score(args.employee_id, args.name, args.output, args.verbose)
    if args.command == "demo":
        return cmd_demo()
    if args.command == "info":
        return cmd_info()
    parser.error(f"unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    sys.exit(main())
