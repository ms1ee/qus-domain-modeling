"""Command-line interface for the platform.

Usage (from the project root):
    python -m src demo  [--employee-id ID] [--name NAME]
    python -m src test  [--employee-id ID] [--name NAME]
    python -m src score [--employee-id ID] [--name NAME] [--format text|json] [--output PATH]
    python -m src all   [--employee-id ID] [--name NAME] [--format text|json] [--output PATH]
"""

import argparse
import os
import sys
import unittest

from src import scoring
from src import utils


def run_unit_tests(tests_dir=scoring.TESTS_DIR, verbosity=2):
    """Run all unit tests in ``tests_dir``. Returns True when all pass."""
    if not os.path.isdir(tests_dir):
        print(f"No tests directory found at: {tests_dir}")
        return False
    scoring.ensure_import_path()
    loader = unittest.TestLoader()
    suite = loader.discover(
        start_dir=tests_dir, pattern="test_*.py", top_level_dir=tests_dir
    )
    result = unittest.TextTestRunner(verbosity=verbosity).run(suite)
    return result.wasSuccessful()


def run_demo():
    """Execute every data processing function with sample data and print results."""
    print("Numeric comparator:")
    print("  compare_numbers(1, 2) =", utils.compare_numbers(1, 2))
    print("  compare_numbers(2, 2) =", utils.compare_numbers(2, 2))
    print("  compare_numbers(3, 2) =", utils.compare_numbers(3, 2))

    print("Conditional filter:")
    print("  filter_data([1, 2, 3, 4], lambda x: x % 2 == 0) =",
          utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))

    print("Dynamic adder generator:")
    add5 = utils.create_adder(5)
    print("  create_adder(5)(10) =", add5(10))

    print("Unique list extractor:")
    print("  extract_unique(['a', 'b', 'a', 'c']) =",
          utils.extract_unique(["a", "b", "a", "c"]))

    print("Recursive replacer:")
    print("  recursive_replace({'k': [1, {'x': 1}]}, 1, 9) =",
          utils.recursive_replace({"k": [1, {"x": 1}]}, 1, 9))

    print("Batch mapper & replacer:")
    print("  batch_map_replace(['red', ['blue']], {'red': 'R', 'blue': 'B'}) =",
          utils.batch_map_replace(["red", ["blue"]], {"red": "R", "blue": "B"}))
    return 0


def _print_identity(employee_id, name):
    print(f"Submitted by: {name or 'anonymous'} (ID: {employee_id or 'anonymous'})")


def _do_score(args):
    _print_identity(args.employee_id, args.name)
    report = scoring.run_scoring(
        employee_id=args.employee_id,
        name=args.name,
        output_format=args.format,
        output_path=args.output,
    )
    print(scoring.format_report(report, args.format))
    if args.output:
        print(f"Report written to: {args.output}")
    return 0


def build_parser():
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description="Localized data processing and automated testing platform.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    def add_identity(sub):
        sub.add_argument("--employee-id", dest="employee_id", default=None,
                         help="Employee ID for result archiving")
        sub.add_argument("--name", dest="name", default=None,
                         help="Submitter name for result archiving")

    def add_score_options(sub):
        sub.add_argument("--format", choices=scoring.SUPPORTED_FORMATS,
                         default="text", help="Report output format")
        sub.add_argument("--output", default=None,
                         help="Optional file path to write the report to")

    add_identity(subparsers.add_parser("demo", help="Run all functions with sample data"))
    add_identity(subparsers.add_parser("test", help="Run all unit tests"))
    score_parser = subparsers.add_parser("score", help="Compute local score report")
    add_identity(score_parser)
    add_score_options(score_parser)
    all_parser = subparsers.add_parser("all", help="Run tests and compute score")
    add_identity(all_parser)
    add_score_options(all_parser)
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "demo":
        return run_demo()
    if args.command == "test":
        _print_identity(args.employee_id, args.name)
        return 0 if run_unit_tests() else 1
    if args.command == "score":
        return _do_score(args)
    if args.command == "all":
        _print_identity(args.employee_id, args.name)
        tests_ok = run_unit_tests()
        score_code = _do_score(args)
        return 0 if tests_ok and score_code == 0 else 1
    parser.error(f"Unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    sys.exit(main())
