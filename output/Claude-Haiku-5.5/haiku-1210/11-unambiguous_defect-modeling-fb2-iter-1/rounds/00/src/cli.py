"""Command-line interface for the platform."""

import argparse
import json
import os
import sys
from typing import List, Optional

from . import utils
from .scoring import DEFAULT_REPORT_DIR, ScoringScript, UnitTestRecord


def _common_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--employee-id", default="",
                        help="Employee ID used for identity marking")
    common.add_argument("--name", default="",
                        help="User name used for identity marking")
    common.add_argument("--output-dir", default=DEFAULT_REPORT_DIR,
                        help="Directory for saved score reports")
    return common


def build_parser() -> argparse.ArgumentParser:
    common = _common_parser()
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description="Localized data processing and automated testing platform.",
        parents=[common],
    )
    sub = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")
    sub.add_parser("demo", parents=[common],
                   help="Run the data processing functions on sample data")
    sub.add_parser("test", parents=[common],
                   help="Run all unit tests in tests/")
    sub.add_parser("score", parents=[common],
                   help="Run tests and produce a score report")
    sub.add_parser("all", parents=[common],
                   help="Demo, run tests and produce a score report")
    return parser


def run_demo() -> None:
    """Print results of each data processing function on sample data."""
    print("compare_numbers(2, 5) =", utils.compare_numbers(2, 5))
    print("compare_numbers(5, 5) =", utils.compare_numbers(5, 5))
    print("compare_numbers(7, 5) =", utils.compare_numbers(7, 5))

    numbers = [-3, 0, 4, 9, 12]
    print("filter_data(>0) =", utils.filter_data(numbers, lambda x: x > 0))

    add_ten = utils.create_adder(10)
    print("create_adder(10)(5) =", add_ten(5))

    print("extract_unique =", utils.extract_unique([3, 1, 3, "a", "a", 2, 1]))

    template = {"host": "{env}", "replicas": [{"zone": "{env}"}, "static"]}
    print("recursive_replace =", json.dumps(
        utils.recursive_replace(template, "{env}", "prod")))

    labels = {"fruit": "apple", "tags": ["red", "fresh"]}
    print("batch_map_replace =", json.dumps(
        utils.batch_map_replace(labels, {"apple": "pear", "red": "green"})))


def _print_test_summary(records: List[UnitTestRecord]) -> bool:
    total = len(records)
    passed = sum(1 for r in records if r.passed)
    print(f"Unit tests: {passed}/{total} passed")
    for record in records:
        if not record.passed:
            print(f"  FAILED: {record.testId} ({record.scenarioType})")
    if total == 0:
        print("No unit tests found in tests/")
        return False
    return passed == total


def _print_report(report) -> None:
    print(json.dumps(report.to_dict(), indent=2, ensure_ascii=False))


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    scorer = ScoringScript()

    if args.command == "demo":
        run_demo()
        return 0

    if args.command == "test":
        records = scorer.collect_results()
        return 0 if _print_test_summary(records) else 1

    if args.command == "score":
        report, path, _ = scorer.run(args.employee_id, args.name, args.output_dir)
        _print_report(report)
        print(f"Report saved to: {os.path.abspath(path)}")
        return 0

    if args.command == "all":
        run_demo()
        print()
        report, path, records = scorer.run(args.employee_id, args.name, args.output_dir)
        all_passed = _print_test_summary(records)
        print()
        _print_report(report)
        print(f"Report saved to: {os.path.abspath(path)}")
        return 0 if all_passed else 1

    parser.error(f"unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    sys.exit(main())
