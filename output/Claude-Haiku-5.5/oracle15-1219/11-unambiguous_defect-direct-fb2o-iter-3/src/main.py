"""Command-line entry point.

Examples:
    python src/main.py --id E1001 --name "Alice"
    python src/main.py --id E1001 --name "Alice" --skip-tests
    python src/main.py --id E1001 --name "Alice" --output reports/alice.json
"""

import argparse
import os
import sys

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from src.utils import (  # noqa: E402
    batch_map_replace,
    compare_numbers,
    create_adder,
    extract_unique,
    filter_data,
    recursive_replace,
)
from src import scoring  # noqa: E402


def run_demo():
    """Execute every data processing function once and print the results."""
    print("== Data Processing Demo ==")
    print("compare_numbers(3, 5)        ->", compare_numbers(3, 5))
    print("compare_numbers(5, 5)        ->", compare_numbers(5, 5))
    print("compare_numbers(7, 5)        ->", compare_numbers(7, 5))
    print("filter_data([1,2,3,4], even) ->", filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))
    print("create_adder(10)(5)          ->", create_adder(10)(5))
    print("extract_unique([3,1,3,2,1])  ->", extract_unique([3, 1, 3, 2, 1]))
    print("recursive_replace(nested)    ->", recursive_replace(
        {"a": [1, {"b": 1}], "c": (1, 2)}, 1, 0))
    print("batch_map_replace(list)      ->", batch_map_replace(
        ["cat", "dog", "bird"], {"cat": "feline", "dog": "canine"}))


def build_parser():
    parser = argparse.ArgumentParser(
        description="Data processing and automated testing platform.")
    parser.add_argument("--id", dest="user_id", default=None,
                        help="Employee ID used to identify the submission")
    parser.add_argument("--name", dest="user_name", default=None,
                        help="User name used to identify the submission")
    parser.add_argument("--skip-demo", action="store_true",
                        help="Do not run the functional demo")
    parser.add_argument("--skip-tests", action="store_true",
                        help="Do not run unit tests and scoring")
    parser.add_argument("--output", default=None,
                        help="Optional path to save the JSON score report")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    print("Submission: id={} name={}".format(args.user_id or "-", args.user_name or "-"))

    if not args.skip_demo:
        run_demo()

    if args.skip_tests:
        return 0

    report = scoring.run_scoring(user_id=args.user_id, user_name=args.user_name)
    print(scoring.format_report(report))
    if args.output:
        scoring.save_report(report, args.output)
        print("Report saved to {}".format(args.output))
    return 0 if report["total_score"] >= scoring.MAX_SCORE else 1


if __name__ == "__main__":
    sys.exit(main())
