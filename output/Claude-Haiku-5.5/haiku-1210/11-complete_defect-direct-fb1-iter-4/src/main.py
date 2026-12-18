"""Command-line entry point for the localized data processing platform.

Examples:
    python src/main.py --user-id E001 --name Alice demo
    python src/main.py --user-id E001 --name Alice test
    python src/main.py --user-id E001 --name Alice score --output-dir reports
    python src/main.py --user-id E001 --name Alice all
"""

import argparse
import os
import sys
import unittest

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import scoring  # noqa: E402
import utils  # noqa: E402

TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")
DEFAULT_REPORT_DIR = os.path.join(PROJECT_ROOT, "reports")


def build_parser():
    """Build the argument parser with identity flags and sub-commands."""
    parser = argparse.ArgumentParser(
        prog="dataplatform",
        description="Localized data processing and automated testing platform.",
    )
    parser.add_argument(
        "--user-id", default="anonymous",
        help="Submitter identity, e.g. employee ID (default: anonymous).",
    )
    parser.add_argument(
        "--name", default="anonymous",
        help="Submitter name (default: anonymous).",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("demo", help="Run demonstrations of all data processing functions.")
    subparsers.add_parser("test", help="Run all automated unit tests in tests/.")

    score_parser = subparsers.add_parser("score", help="Compute local scores and archive the report.")
    score_parser.add_argument(
        "--output-dir", default=DEFAULT_REPORT_DIR,
        help="Directory for the JSON report (default: reports/ in project root).",
    )
    score_parser.add_argument(
        "--no-save", action="store_true", help="Do not write the JSON report file.",
    )

    all_parser = subparsers.add_parser("all", help="Run demo, tests and scoring in one command.")
    all_parser.add_argument(
        "--output-dir", default=DEFAULT_REPORT_DIR,
        help="Directory for the JSON report (default: reports/ in project root).",
    )
    all_parser.add_argument(
        "--no-save", action="store_true", help="Do not write the JSON report file.",
    )
    return parser


def print_identity(user_id, name):
    print(f"User ID: {user_id} | Name: {name}")


def run_demo():
    """Print examples of every data processing function."""
    print("--- compare_numbers ---")
    print(f"compare_numbers(3, 5)  = {utils.compare_numbers(3, 5)}")
    print(f"compare_numbers(5, 5)  = {utils.compare_numbers(5, 5)}")
    print(f"compare_numbers(7.5, 2) = {utils.compare_numbers(7.5, 2)}")

    print("--- filter_data ---")
    print(f"filter_data([1, 2, 3, 4, 5], lambda x: x % 2 == 0) = "
          f"{utils.filter_data([1, 2, 3, 4, 5], lambda x: x % 2 == 0)}")

    print("--- create_adder ---")
    add_10 = utils.create_adder(10)
    print(f"create_adder(10)(5) = {add_10(5)}")

    print("--- extract_unique ---")
    print(f"extract_unique(['a', 'b', 'a', 'c', 'b']) = "
          f"{utils.extract_unique(['a', 'b', 'a', 'c', 'b'])}")

    print("--- recursive_replace ---")
    data = {"name": "x", "items": [1, "x", {"deep": "x"}], "count": 3}
    print(f"recursive_replace(data, 'x', 'y') = "
          f"{utils.recursive_replace(data, 'x', 'y')}")

    print("--- batch_map_replace ---")
    mapping = {"US": "United States", "UK": "United Kingdom"}
    print(f"batch_map_replace(['US', 'UK', 'FR'], mapping) = "
          f"{utils.batch_map_replace(['US', 'UK', 'FR'], mapping)}")
    return 0


def run_tests():
    """Run all unit tests in the tests/ directory with verbose output."""
    if not os.path.isdir(TESTS_DIR):
        print(f"Tests directory not found: {TESTS_DIR}")
        return 1
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=TESTS_DIR, pattern="test_*.py", top_level_dir=TESTS_DIR)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


def run_score(user_id, name, output_dir, no_save):
    """Compute scores, print the report, and optionally archive it as JSON."""
    report = scoring.calculate_scores(TESTS_DIR, user_id=user_id, name=name)
    print(scoring.format_report(report))
    if not no_save:
        path = scoring.save_report(report, output_dir)
        print(f"Report saved to: {path}")
    return 0


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    print_identity(args.user_id, args.name)

    if args.command == "demo":
        return run_demo()
    if args.command == "test":
        return run_tests()
    if args.command == "score":
        return run_score(args.user_id, args.name, args.output_dir, args.no_save)
    if args.command == "all":
        demo_code = run_demo()
        test_code = run_tests()
        score_code = run_score(args.user_id, args.name, args.output_dir, args.no_save)
        return 0 if demo_code == 0 and test_code == 0 and score_code == 0 else 1

    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
