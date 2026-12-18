"""Command-line entry point.

Examples:
    python src/main.py --user-id E001 --name Alice
    python src/main.py --skip-demo --report reports/alice.json --user-id E001 --name Alice
"""

import argparse
import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from utils import (  # noqa: E402
    batch_map_replace,
    compare_numbers,
    create_adder,
    extract_unique,
    filter_data,
    recursive_replace,
)
from scoring import format_report, run_scoring, save_report  # noqa: E402


def build_parser():
    parser = argparse.ArgumentParser(
        description="Localized data processing and automated testing platform."
    )
    parser.add_argument("--user-id", dest="user_id", default=None,
                        help="Employee ID or other user identifier.")
    parser.add_argument("--name", dest="name", default=None,
                        help="User name for result archiving.")
    parser.add_argument("--report", dest="report", default=None,
                        help="Path to save the score report as JSON.")
    parser.add_argument("--skip-demo", dest="skip_demo", action="store_true",
                        help="Do not run the functional demonstration.")
    parser.add_argument("--skip-tests", dest="skip_tests", action="store_true",
                        help="Do not run the unit tests and scoring.")
    return parser


def run_demo():
    """Execute every data processing function with sample inputs and print results."""
    print("--- Functional demonstration ---")
    print("compare_numbers(3, 5)          ->", compare_numbers(3, 5))
    print("compare_numbers(5, 5)          ->", compare_numbers(5, 5))
    print("compare_numbers(7, 5)          ->", compare_numbers(7, 5))
    print("filter_data([1,2,3,4], even)   ->",
          filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))
    add10 = create_adder(10)
    print("create_adder(10)(5)            ->", add10(5))
    print("extract_unique([3,1,3,2,1])    ->", extract_unique([3, 1, 3, 2, 1]))
    config = {"host": "$ENV", "nested": ["$ENV", {"k": "$ENV"}]}
    print("recursive_replace(config)      ->",
          recursive_replace(config, "$ENV", "prod"))
    print("batch_map_replace(['a','b'])   ->",
          batch_map_replace(["a", "b", "c"], {"a": "x", "b": "y"}))
    print("--- End of demonstration ---\n")


def main(argv=None):
    args = build_parser().parse_args(argv)

    print(f"User ID: {args.user_id or '-'}   Name: {args.name or '-'}")

    if not args.skip_demo:
        run_demo()

    if args.skip_tests:
        return 0

    report = run_scoring()
    print(format_report(report, user_id=args.user_id, name=args.name))

    if args.report:
        save_report(report, args.report, user_id=args.user_id, name=args.name)
        print(f"Report saved to {args.report}")

    all_passed = report["total_tests"] > 0 and report["total_failed"] == 0
    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
