"""Command-line entry point.

Examples:
    python src/main.py --user-id E1001 --user-name "Alice"
    python src/main.py --demo --skip-tests
    python src/main.py --user-id E1001 --user-name Alice --report report.json
"""

import argparse
import json
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(SRC_DIR)
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import utils  # noqa: E402
from scoring import build_report, format_report, run_tests  # noqa: E402


def run_demo():
    """Print example outputs of every data processing function."""
    print("Demo of data processing functions")
    print("-" * 40)
    print("compare_numbers(3, 5)          ->", utils.compare_numbers(3, 5))
    print("compare_numbers(5, 5)          ->", utils.compare_numbers(5, 5))
    print("compare_numbers(7, 5)          ->", utils.compare_numbers(7, 5))
    print("filter_data([1,2,3,4], even)   ->", utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))
    add10 = utils.create_adder(10)
    print("create_adder(10)(5)            ->", add10(5))
    print("extract_unique([3,1,3,2,1])    ->", utils.extract_unique([3, 1, 3, 2, 1]))
    nested = {"a": [1, {"b": 1}], "c": (1, 2)}
    print("recursive_replace(nested,1,9)  ->", utils.recursive_replace(nested, 1, 9))
    print("batch_map_replace(['x','y'],   ")
    print("    {'x': 'X', 'y': 'Y'})      ->", utils.batch_map_replace(["x", "y", "z"], {"x": "X", "y": "Y"}))
    print("-" * 40)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="Data processing and automated testing platform."
    )
    parser.add_argument("--user-id", default="anonymous", help="Employee ID or other user identifier.")
    parser.add_argument("--user-name", default="anonymous", help="User name.")
    parser.add_argument(
        "--tests-dir",
        default=os.path.join(ROOT_DIR, "tests"),
        help="Directory containing the unit tests (default: tests/).",
    )
    parser.add_argument("--report", default=None, help="Optional path to write the score report as JSON.")
    parser.add_argument("--demo", action="store_true", help="Print demonstration output of all functions.")
    parser.add_argument("--skip-tests", action="store_true", help="Do not run the unit tests.")
    return parser.parse_args(argv)


def main(argv=None):
    """Run the demo and/or tests. Returns the process exit code."""
    args = parse_args(argv)

    if args.demo or args.skip_tests:
        run_demo()

    if args.skip_tests:
        return 0

    if not os.path.isdir(args.tests_dir):
        print(f"Error: tests directory not found: {args.tests_dir}", file=sys.stderr)
        return 2

    print(f"Running tests for user {args.user_id} ({args.user_name}) ...")
    modules, failures = run_tests(args.tests_dir)
    report = build_report(modules, failures, args.user_id, args.user_name)
    print(format_report(report))

    if args.report:
        with open(args.report, "w", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2, ensure_ascii=False)
        print(f"Report written to {args.report}")

    return 0 if report["failed_tests"] == 0 and report["total_tests"] > 0 else 1


if __name__ == "__main__":
    sys.exit(main())
