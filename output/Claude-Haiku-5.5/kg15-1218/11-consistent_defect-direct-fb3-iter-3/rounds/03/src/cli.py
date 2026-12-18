"""Command-line entry point for the data processing and testing platform.

Usage examples:
    python src/cli.py                       # run demo, tests and scoring
    python src/cli.py test                  # run unit tests only
    python src/cli.py score --user-id 1001 --name Alice
    python src/cli.py demo
"""

import argparse
import os
import re
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import scoring  # noqa: E402
import utils  # noqa: E402

PROJECT_ROOT = os.path.dirname(SRC_DIR)
REPORT_DIR = os.path.join(PROJECT_ROOT, "reports")


def build_parser():
    parser = argparse.ArgumentParser(
        prog="dataplat",
        description="Local data processing and automated testing platform.",
    )
    parser.add_argument(
        "command",
        nargs="?",
        default="all",
        choices=["demo", "test", "score", "all"],
        help="demo: show examples; test: run unit tests; "
             "score: run tests and produce score report; all: everything (default)",
    )
    parser.add_argument("--user-id", default=None, help="employee ID or user identifier")
    parser.add_argument("--name", default=None, help="user name")
    parser.add_argument("--report", default=None, help="path of the JSON score report")
    parser.add_argument(
        "--tests-dir", default=scoring.DEFAULT_TESTS_DIR, help="directory containing tests"
    )
    return parser


def run_demo():
    print("Demo of data processing utilities")
    print("-" * 40)
    print("compare_numbers(3, 5)          ->", utils.compare_numbers(3, 5))
    print("compare_numbers(5, 5)          ->", utils.compare_numbers(5, 5))
    print("compare_numbers(7, 5)          ->", utils.compare_numbers(7, 5))
    print("filter_data([1,2,3,4], even)   ->",
          utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))
    add10 = utils.create_adder(10)
    print("create_adder(10)(5)            ->", add10(5))
    print("extract_unique([1,2,2,3,1,4])  ->", utils.extract_unique([1, 2, 2, 3, 1, 4]))
    print("recursive_replace({'a':[1,{'b':1}]}, 1, 9) ->",
          utils.recursive_replace({"a": [1, {"b": 1}]}, 1, 9))
    print("batch_map_replace(['x','y'], {'x':'X'}) ->",
          utils.batch_map_replace(["x", "y"], {"x": "X"}))
    print("-" * 40)


def run_tests(tests_dir):
    suite = scoring.discover_suite(tests_dir)
    import unittest

    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return result.wasSuccessful()


def _default_report_path(user_id):
    safe_id = re.sub(r"[^A-Za-z0-9_.-]", "_", user_id) if user_id else "anonymous"
    return os.path.join(REPORT_DIR, f"score_{safe_id}.json")


def main(argv=None):
    args = build_parser().parse_args(argv)

    identity = f"user_id={args.user_id or '-'} name={args.name or '-'}"
    print(f"Running platform [{identity}]")

    exit_code = 0
    try:
        if args.command in ("demo", "all"):
            run_demo()

        if args.command in ("test", "all"):
            if not run_tests(args.tests_dir):
                exit_code = 1

        if args.command in ("score", "all"):
            report = scoring.build_report(
                tests_dir=args.tests_dir, user_id=args.user_id, name=args.name
            )
            print(scoring.format_report(report))
            path = args.report or _default_report_path(args.user_id)
            scoring.save_report(report, path)
            print(f"Report saved to: {path}")
    except FileNotFoundError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
