"""Command-line entry point for the data processing and testing platform.

Examples:
    python src/main.py                       # demo + tests + score
    python src/main.py --test                # run unit tests only
    python src/main.py --score --id 1001 --name "Alice" --report out/score.json
"""

import argparse
import os
import sys
import unittest

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")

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
    print("== Data processing demo ==")
    print("compare_numbers(3, 5)      ->", compare_numbers(3, 5))
    print("compare_numbers(5, 5)      ->", compare_numbers(5, 5))
    print("compare_numbers(7, 2.5)    ->", compare_numbers(7, 2.5))
    print(
        "filter_data([1..10], even) ->",
        filter_data(range(1, 11), lambda x: x % 2 == 0),
    )
    add10 = create_adder(10)
    print("create_adder(10)(5)        ->", add10(5))
    print("extract_unique([3,1,3,2,1])->", extract_unique([3, 1, 3, 2, 1]))
    print(
        "recursive_replace(nested)  ->",
        recursive_replace({"a": [1, {"b": 1}], "c": 2}, 1, "one"),
    )
    print(
        "batch_map_replace(list)    ->",
        batch_map_replace(["cat", "dog", "bird"], {"cat": "kitty", "dog": "puppy"}),
    )
    print()


def run_tests():
    """Discover and run all unit tests under tests/. Returns True on success."""
    print("== Unit tests ==")
    if not os.path.isdir(TESTS_DIR):
        print(f"No tests directory found at {TESTS_DIR}")
        return False
    loader = unittest.TestLoader()
    suite = loader.discover(
        start_dir=TESTS_DIR, pattern="test_*.py", top_level_dir=TESTS_DIR
    )
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    print()
    return result.wasSuccessful()


def build_parser():
    parser = argparse.ArgumentParser(
        prog="dataplatform",
        description="Local data processing and automated testing platform.",
    )
    parser.add_argument("--id", dest="user_id", help="Employee ID / user identifier")
    parser.add_argument("--name", help="Participant name")
    parser.add_argument("--demo", action="store_true", help="Run the function demo")
    parser.add_argument("--test", action="store_true", help="Run unit tests")
    parser.add_argument("--score", action="store_true", help="Run scoring and print report")
    parser.add_argument("--all", action="store_true", help="Demo, tests and scoring (default)")
    parser.add_argument("--report", metavar="PATH", help="Write score report as JSON to PATH")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    identity = {"user_id": args.user_id, "name": args.name}
    if args.user_id or args.name:
        print(f"Submission by: id={args.user_id or '-'} name={args.name or '-'}")
        print()

    no_action = not (args.demo or args.test or args.score)
    do_all = args.all or no_action
    do_demo = do_all or args.demo
    do_tests = do_all or args.test
    do_score = do_all or args.score

    exit_code = 0
    if do_demo:
        run_demo()
    if do_tests:
        if not run_tests():
            exit_code = 1
    if do_score:
        report = scoring.run_scoring(identity=identity, report_path=args.report)
        scoring.print_report(report)
        if args.report:
            print(f"Report written to {args.report}")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
