"""Command-line interface for the data processing and testing platform.

Examples:
    python -m src --all --user-id E1001 --name Alice
    python -m src --run-tests
    python -m src --score --output report.json
    python -m src --compare 3 5
"""

import argparse
import sys
import unittest

from src import score
from src import utils


def build_parser():
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description="Local data processing and automated testing platform.",
    )
    parser.add_argument("--user-id", "--employee-id", dest="user_id", default=None,
                        help="Employee ID or user identifier for result archiving")
    parser.add_argument("--name", default=None, help="User name for result archiving")
    parser.add_argument("--compare", nargs=2, type=float, metavar=("A", "B"),
                        help="Compare two numbers and print -1, 0 or 1")
    parser.add_argument("--demo", action="store_true",
                        help="Run a demonstration of all data processing functions")
    parser.add_argument("--run-tests", action="store_true",
                        help="Run all unit tests in tests/")
    parser.add_argument("--score", action="store_true",
                        help="Run tests and print local score report")
    parser.add_argument("--output", default=None,
                        help="Path of JSON score report (used with --score or --all)")
    parser.add_argument("--all", action="store_true",
                        help="Run demo, unit tests and scoring in one command")
    return parser


def run_demo():
    print("Numeric comparison  compare_numbers(3, 5)        ->", utils.compare_numbers(3, 5))
    print("Conditional filter  filter_data([1..6], even)    ->",
          utils.filter_data([1, 2, 3, 4, 5, 6], lambda x: x % 2 == 0))
    add10 = utils.create_adder(10)
    print("Dynamic adder       create_adder(10)(5)          ->", add10(5))
    print("Unique extraction   extract_unique([3,1,3,2,1])  ->",
          utils.extract_unique([3, 1, 3, 2, 1]))
    print("Recursive replace   recursive_replace(...)       ->",
          utils.recursive_replace({"a": [1, 2, {"b": 2}]}, 2, 20))
    print("Batch map replace   batch_map_replace(...)       ->",
          utils.batch_map_replace(["cat", "dog", "bird"], {"cat": "kitty", "dog": "puppy"}))


def run_unit_tests():
    suite = score.discover_tests()
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.user_id or args.name:
        print(f"User ID: {args.user_id or '-'}    Name: {args.name or '-'}")

    if not any([args.compare, args.demo, args.run_tests, args.score, args.all]):
        parser.print_help()
        return 0

    exit_code = 0

    if args.compare:
        a, b = args.compare
        try:
            print(utils.compare_numbers(a, b))
        except TypeError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            exit_code = 1

    if args.demo or args.all:
        run_demo()

    if args.run_tests or args.all:
        exit_code |= run_unit_tests()

    if args.score or args.all:
        exit_code |= score.evaluate(user_id=args.user_id, name=args.name, output=args.output)

    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
