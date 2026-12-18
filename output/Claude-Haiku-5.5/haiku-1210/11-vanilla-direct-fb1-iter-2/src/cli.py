"""Command-line interface for the data processing platform."""

import argparse
import os
import sys
import unittest

from src import utils
from src import scorer


def _identity_header(name, user_id):
    return f"Submitted by: {name} (ID: {user_id})"


def run_demo(name="anonymous", user_id="anonymous"):
    """Execute every data processing function with sample data and print results."""
    print("=" * 64)
    print("Data Processing Demo")
    print(_identity_header(name, user_id))
    print("=" * 64)

    print("1. compare_numbers(3, 7)          ->", utils.compare_numbers(3, 7))
    print("   compare_numbers(7, 7)          ->", utils.compare_numbers(7, 7))
    print("   compare_numbers(9.5, 2)        ->", utils.compare_numbers(9.5, 2))

    values = [1, -2, 3, -4, 5, 0]
    print("2. filter_data(values, x > 0)     ->",
          utils.filter_data(values, lambda x: x > 0))

    add_ten = utils.create_adder(10)
    print("3. create_adder(10)(5)            ->", add_ten(5))

    logs = ["alice", "bob", "alice", "carol", "bob", "dave"]
    print("4. extract_unique(logs)           ->", utils.extract_unique(logs))

    config = {
        "host": "{{ENV}}",
        "ports": ["{{ENV}}", 8080],
        "nested": {"env": "{{ENV}}", "level": 2},
    }
    print("5. recursive_replace(config)      ->",
          utils.recursive_replace(config, "{{ENV}}", "production"))

    labels = {"a": "x", "b": "y", "c": ["x", "z"]}
    print("6. batch_map_replace(labels)      ->",
          utils.batch_map_replace(labels, {"x": "X", "y": "Y"}))
    print()
    return 0


def run_tests(verbosity=2):
    """Run all unit tests in tests/ with unittest and return the exit status."""
    scorer._ensure_import_paths()
    tests_dir = scorer.TESTS_DIR
    if not os.path.isdir(tests_dir):
        print(f"No tests directory found at {tests_dir}")
        return 1
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=tests_dir, pattern="test_*.py", top_level_dir=tests_dir)
    runner = unittest.TextTestRunner(verbosity=verbosity)
    result = runner.run(suite)
    return 0 if result.wasSuccessful() else 1


def build_parser():
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description="Localized data processing and automated testing platform.",
    )
    parser.add_argument("--user-id", default="anonymous",
                        help="Employee ID or other identifier for result archiving")
    parser.add_argument("--name", default="anonymous",
                        help="Submitter name")
    parser.add_argument("--report-dir", default=scorer.REPORT_DIR,
                        help="Directory where the JSON score report is written")
    subparsers = parser.add_subparsers(dest="command")
    subparsers.add_parser("all", help="Run demo, tests and scoring (default)")
    subparsers.add_parser("demo", help="Run the data processing demo")
    subparsers.add_parser("test", help="Run unit tests with verbose output")
    subparsers.add_parser("score", help="Run tests and produce the score report")
    parser.set_defaults(command="all")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    scorer._ensure_import_paths()

    if args.command == "demo":
        return run_demo(args.name, args.user_id)

    if args.command == "test":
        return run_tests()

    if args.command == "score":
        result = scorer.run_scoring(args.user_id, args.name,
                                    report_dir=args.report_dir)
        return 0 if result["all_passed"] else 1

    # "all"
    run_demo(args.name, args.user_id)
    result = scorer.run_scoring(args.user_id, args.name,
                                report_dir=args.report_dir)
    return 0 if result["all_passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
