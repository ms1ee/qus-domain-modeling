"""Command-line entry point: runs demo operations, unit tests and local scoring."""

import argparse
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import scoring  # noqa: E402
from utils import (  # noqa: E402
    batch_map_replace,
    compare_numbers,
    create_adder,
    extract_unique,
    filter_data,
    recursive_replace,
)


def run_demo():
    """Execute every data processing function once and print the results."""
    print("--- Data Processing Demo ---")
    print("compare_numbers(3, 7)        ->", compare_numbers(3, 7))
    print("compare_numbers(7, 7)        ->", compare_numbers(7, 7))
    print("compare_numbers(9, 2)        ->", compare_numbers(9, 2))
    print("filter_data([1..10], even)   ->",
          filter_data(list(range(1, 11)), lambda x: x % 2 == 0))
    add_five = create_adder(5)
    print("create_adder(5)(10)          ->", add_five(10))
    print("extract_unique([3,1,3,2,1])  ->", extract_unique([3, 1, 3, 2, 1]))
    print("recursive_replace(nested)    ->",
          recursive_replace({"a": [1, 2, {"b": 2}], "c": 2}, 2, 20))
    print("batch_map_replace(list)      ->",
          batch_map_replace(["red", "blue", "green"], {"red": "R", "blue": "B"}))
    print()


def build_parser():
    parser = argparse.ArgumentParser(
        description="Data processing and automated testing platform."
    )
    parser.add_argument("--user-id", dest="user_id", default=None,
                        help="Employee ID or other user identifier.")
    parser.add_argument("--name", default=None, help="User name.")
    parser.add_argument("--no-demo", action="store_true",
                        help="Skip the data processing demo.")
    parser.add_argument("--no-tests", action="store_true",
                        help="Skip running unit tests and scoring.")
    parser.add_argument("--report", default=None, metavar="PATH",
                        help="Write a JSON score report to PATH.")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)

    if args.user_id or args.name:
        print(f"User ID: {args.user_id or '-'}    Name: {args.name or '-'}")
        print()

    if not args.no_demo:
        run_demo()

    if args.no_tests:
        return 0

    summary = scoring.evaluate()
    print(scoring.format_report(summary, args.user_id, args.name))

    if args.report:
        payload = scoring.build_report_payload(summary, args.user_id, args.name)
        scoring.write_json_report(payload, args.report)
        print(f"JSON report written to: {args.report}")

    return 0 if scoring.all_passed(summary) else 1


if __name__ == "__main__":
    sys.exit(main())
