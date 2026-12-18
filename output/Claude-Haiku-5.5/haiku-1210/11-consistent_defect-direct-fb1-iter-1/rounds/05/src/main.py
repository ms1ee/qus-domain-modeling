"""Command-line entry point.

Usage (from the project root):
    python -m src.main [demo|test|score|all] [--user-id ID] [--name NAME]
"""

import argparse
import os
import sys

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from src import scoring  # noqa: E402
from src import utils  # noqa: E402


def run_demo() -> None:
    """Execute every data processing function with sample inputs and print results."""
    print("== Numeric Comparator ==")
    print("compare_numbers(1, 2) ->", utils.compare_numbers(1, 2))
    print("compare_numbers(2, 2) ->", utils.compare_numbers(2, 2))
    print("compare_numbers(3, 2) ->", utils.compare_numbers(3, 2))

    print("\n== Conditional Filter ==")
    print("filter_data([1,2,3,4,5], lambda x: x % 2 == 0) ->",
          utils.filter_data([1, 2, 3, 4, 5], lambda x: x % 2 == 0))

    print("\n== Dynamic Adder Generator ==")
    add_five = utils.create_adder(5)
    print("create_adder(5)(10) ->", add_five(10))

    print("\n== Unique List Extractor ==")
    print("extract_unique(['a','b','a','c','b','d']) ->",
          utils.extract_unique(["a", "b", "a", "c", "b", "d"]))

    print("\n== Recursive Replacer ==")
    nested = {"x": [1, {"y": 1}, (1, 2)], "z": 3}
    print("recursive_replace(nested, 1, 'ONE') ->",
          utils.recursive_replace(nested, 1, "ONE"))

    print("\n== Batch Mapper & Replacer ==")
    mapping = {"red": "R", "green": "G"}
    print("batch_map_replace(['red','blue','green'], mapping) ->",
          utils.batch_map_replace(["red", "blue", "green"], mapping))
    print("batch_map_replace({'color': 'red'}, mapping) ->",
          utils.batch_map_replace({"color": "red"}, mapping))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Data processing and automated testing platform")
    parser.add_argument(
        "command",
        nargs="?",
        default="all",
        choices=["demo", "test", "score", "all"],
        help="demo: run sample operations; test: run unit tests; "
             "score: run tests and archive score report; all: demo + score (default)",
    )
    parser.add_argument("--user-id", dest="user_id", default=None,
                        help="employee ID or other identifier for result archiving")
    parser.add_argument("--name", default=None, help="user name for result archiving")
    args = parser.parse_args(argv)

    exit_code = 0

    if args.command in ("demo", "all"):
        run_demo()

    if args.command == "test":
        ok = scoring.run_tests(verbosity=2)
        exit_code = 0 if ok else 1

    if args.command in ("score", "all"):
        report, path = scoring.generate_score(
            user_id=args.user_id, name=args.name
        )
        print()
        print(scoring.format_report(report))
        print(f"Report archived to: {path}")
        # Fail only when tests actually ran and some did not pass.
        if report["passed_tests"] != report["total_tests"]:
            exit_code = 1

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
