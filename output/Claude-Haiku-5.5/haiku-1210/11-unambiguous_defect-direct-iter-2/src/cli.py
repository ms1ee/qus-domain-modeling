"""Command-line entry point for the data processing and testing platform.

Usage examples (from the project root):
    python src/cli.py demo --employee-id E001 --name "Alice"
    python src/cli.py test
    python src/cli.py score --employee-id E001 --name "Alice" --output reports/score.json
    python src/cli.py all --employee-id E001 --name "Alice" --output reports/all.json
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

import utils  # noqa: E402
import scoring  # noqa: E402


def _identity_parent():
    """Common options shared by all subcommands."""
    parent = argparse.ArgumentParser(add_help=False)
    parent.add_argument("--employee-id", default="unknown", help="employee ID for result archiving")
    parent.add_argument("--name", default="anonymous", help="user name for result archiving")
    parent.add_argument("--output", default=None, help="path of a JSON file to archive the report")
    return parent


def build_parser():
    parent = _identity_parent()
    parser = argparse.ArgumentParser(
        prog="dataplatform",
        description="Localized data processing and automated testing platform.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("demo", parents=[parent], help="run demonstrations of all functions")
    subparsers.add_parser("test", parents=[parent], help="run all unit tests in tests/")
    subparsers.add_parser("score", parents=[parent], help="run tests and output scores")
    subparsers.add_parser("all", parents=[parent], help="run demo followed by scoring")
    return parser


def _identity(args):
    return {"employee_id": args.employee_id, "name": args.name}


def cmd_demo(args):
    print("Identity:", _identity(args))
    print("compare_numbers(3, 5) =", utils.compare_numbers(3, 5))
    print("compare_numbers(5, 5) =", utils.compare_numbers(5, 5))
    print("compare_numbers(7, 5) =", utils.compare_numbers(7, 5))
    print("filter_data([1, 2, 3, 4], lambda x: x % 2 == 0) =",
          utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))
    print("create_adder(10)(5) =", utils.create_adder(10)(5))
    print("extract_unique([3, 1, 3, 2, 1]) =", utils.extract_unique([3, 1, 3, 2, 1]))
    print("recursive_replace({'a': [1, {'b': 1}]}, 1, 9) =",
          utils.recursive_replace({"a": [1, {"b": 1}]}, 1, 9))
    print("batch_map_replace(['cat', 'dog', 'fish'], {'cat': 'feline', ('dog', 'wolf'): 'canine'}) =",
          utils.batch_map_replace(["cat", "dog", "fish"], {"cat": "feline", ("dog", "wolf"): "canine"}))
    return 0


def cmd_test(args):
    if not os.path.isdir(TESTS_DIR):
        print(f"Error: tests directory not found: {TESTS_DIR}", file=sys.stderr)
        return 2
    print("Identity:", _identity(args))
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=TESTS_DIR, pattern="test_*.py", top_level_dir=TESTS_DIR)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


def cmd_score(args):
    try:
        report = scoring.run_scoring(TESTS_DIR, _identity(args))
    except FileNotFoundError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    print(scoring.format_report(report))
    if args.output:
        scoring.save_report(report, args.output)
        print(f"Report archived to: {args.output}")
    return 0


def cmd_all(args):
    cmd_demo(args)
    print()
    return cmd_score(args)


COMMANDS = {
    "demo": cmd_demo,
    "test": cmd_test,
    "score": cmd_score,
    "all": cmd_all,
}


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    return COMMANDS[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
