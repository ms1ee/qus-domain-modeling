"""Command-line entry point: runs demos, unit tests and scoring in one command.

Usage:
    python src/main.py --user-id E001 --user-name "Alice"
    python src/main.py --skip-tests
    python src/main.py --output reports/score.json
"""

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
    """Print a short demonstration of every utility function."""
    print("Demo of data processing functions")
    print("-" * 60)
    print("compare_numbers(3, 5)        =", compare_numbers(3, 5))
    print("compare_numbers(5, 5)        =", compare_numbers(5, 5))
    print("compare_numbers(7, 5)        =", compare_numbers(7, 5))
    print("filter_data([1..6], even)    =",
          filter_data(range(1, 7), lambda x: x % 2 == 0))
    add10 = create_adder(10)
    print("create_adder(10)(5)          =", add10(5))
    print("extract_unique([1,2,2,3,1,4]) =", extract_unique([1, 2, 2, 3, 1, 4]))
    print("recursive_replace(nested)    =",
          recursive_replace({"a": [1, "x", {"b": "x"}]}, "x", "y"))
    print("batch_map_replace(list)      =",
          batch_map_replace(["red", "green", "red"], {"red": "R", "green": "G"}))
    print("-" * 60)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Data processing and automated testing platform."
    )
    parser.add_argument("--user-id", default="unknown",
                        help="Employee ID or other identifier of the submitter")
    parser.add_argument("--user-name", default="unknown",
                        help="Name of the submitter")
    parser.add_argument("--skip-demo", action="store_true",
                        help="Do not print the function demonstration")
    parser.add_argument("--skip-tests", action="store_true",
                        help="Do not run unit tests and scoring")
    parser.add_argument("--output", default=None,
                        help="Path to write the JSON score report")
    args = parser.parse_args(argv)

    print(f"User: {args.user_name} (ID: {args.user_id})")

    if not args.skip_demo:
        run_demo()

    if args.skip_tests:
        return 0

    report = scoring.run_scoring(
        user_id=args.user_id,
        user_name=args.user_name,
        output=args.output,
    )
    return 0 if report["total_score"] == 100 else 1


if __name__ == "__main__":
    sys.exit(main())
