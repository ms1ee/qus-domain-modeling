"""Command-line interface for the data processing and testing platform.

Usage (from the project root):
    python -m src                      # same as "all"
    python -m src demo                 # run demonstrations of every function
    python -m src test                 # run all unit tests in tests/
    python -m src score --user-id E001 --name "Alice"
    python -m src all --user-id E001 --name "Alice"
"""

import argparse
import sys
import unittest

from src import scoring


def _build_parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--user-id", "--id", dest="user_id", default="anonymous",
                        help="Employee ID or other identity marker (default: anonymous)")
    common.add_argument("--name", dest="name", default="",
                        help="Name of the submitter (optional)")

    parser = argparse.ArgumentParser(
        prog="python -m src",
        description="Local data processing and automated testing platform.",
        parents=[common],
    )
    parser.set_defaults(command="all")

    sub = parser.add_subparsers(dest="command")
    sub.add_parser("demo", parents=[common], help="Run demonstrations of all utilities")
    sub.add_parser("test", parents=[common], help="Run all unit tests")
    sub.add_parser("score", parents=[common], help="Run tests, compute module scores and archive report")
    sub.add_parser("all", parents=[common], help="Demo, test and score in one command")
    return parser


def _run_demo():
    scoring.ensure_import_path()
    from utils import (
        compare_numbers,
        filter_data,
        create_adder,
        extract_unique,
        recursive_replace,
        batch_map_replace,
    )

    print("=== Data Processing Demo ===")
    print("compare_numbers(3, 5)        ->", compare_numbers(3, 5))
    print("compare_numbers(5, 5)        ->", compare_numbers(5, 5))
    print("compare_numbers(7, 5)        ->", compare_numbers(7, 5))
    print("filter_data([1,2,3,4], even) ->", filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))
    add10 = create_adder(10)
    print("create_adder(10)(5)          ->", add10(5))
    print("extract_unique([3,1,3,2,1])  ->", extract_unique([3, 1, 3, 2, 1]))
    print("recursive_replace(nested)    ->", recursive_replace(
        {"a": [1, "x", {"b": "x"}], "c": "x"}, "x", "y"))
    print("batch_map_replace(list)      ->", batch_map_replace(
        ["cat", "dog", "bird"], {"cat": "kitten", "dog": "puppy"}))
    print()
    return 0


def _run_tests():
    scoring.ensure_import_path()
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=scoring.TESTS_DIR, pattern="test_*.py")
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    return 0 if result.wasSuccessful() else 1


def _run_score(user_id, name):
    report = scoring.run_scoring(user_id=user_id, name=name, save=True)
    print(scoring.format_report(report))
    if report["report_path"]:
        print(f"Report archived to: {report['report_path']}")
    return 0


def main(argv=None):
    parser = _build_parser()
    args = parser.parse_args(argv)

    command = args.command or "all"
    exit_code = 0

    if command == "demo":
        exit_code = _run_demo()
    elif command == "test":
        exit_code = _run_tests()
    elif command == "score":
        exit_code = _run_score(args.user_id, args.name)
    elif command == "all":
        _run_demo()
        test_code = _run_tests()
        score_code = _run_score(args.user_id, args.name)
        exit_code = 0 if (test_code == 0 and score_code == 0) else 1
    else:
        parser.print_help()
        exit_code = 2

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
