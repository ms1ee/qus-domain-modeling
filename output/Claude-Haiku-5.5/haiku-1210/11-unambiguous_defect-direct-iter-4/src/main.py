"""Command-line entry point.

Usage examples:
    python src/main.py all --user-id E001 --user-name "Alice"
    python src/main.py demo
    python src/main.py test
    python src/main.py score --user-id E001 --user-name "Alice" --report-dir reports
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

import scorer  # noqa: E402
import utils  # noqa: E402


def run_demo() -> int:
    """Print a demonstration of every data processing function."""
    print("--- Numeric Comparator ---")
    print("compare_numbers(1, 2) =", utils.compare_numbers(1, 2))
    print("compare_numbers(2, 2) =", utils.compare_numbers(2, 2))
    print("compare_numbers(3, 2) =", utils.compare_numbers(3, 2))

    print("--- Conditional Filter ---")
    print("filter_data([1, 2, 3, 4], lambda x: x % 2 == 0) =",
          utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))

    print("--- Dynamic Adder Generator ---")
    add10 = utils.create_adder(10)
    print("create_adder(10)(5) =", add10(5))

    print("--- Unique List Extractor ---")
    print("extract_unique([3, 1, 3, 2, 1]) =", utils.extract_unique([3, 1, 3, 2, 1]))

    print("--- Recursive Replacer ---")
    print("recursive_replace({'a': [1, 2, {'b': 2}]}, 2, 20) =",
          utils.recursive_replace({"a": [1, 2, {"b": 2}]}, 2, 20))

    print("--- Batch Mapper & Replacer ---")
    print("batch_map_replace(['cat', 'dog', 'bird'], {'cat': 'miao', 'dog': 'wang'}) =",
          utils.batch_map_replace(["cat", "dog", "bird"], {"cat": "miao", "dog": "wang"}))
    return 0


def run_tests() -> int:
    """Run all unit tests under tests/ and return an exit code."""
    if not os.path.isdir(TESTS_DIR):
        print(f"tests directory not found: {TESTS_DIR}")
        return 1
    suite = unittest.TestLoader().discover(start_dir=TESTS_DIR, pattern="test_*.py",
                                           top_level_dir=TESTS_DIR)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Localized data processing and automated testing platform.")
    parser.add_argument("command", nargs="?", default="all",
                        choices=["all", "demo", "test", "score"],
                        help="all: demo + tests + score; demo: show functions; "
                             "test: run unit tests; score: run tests and score report")
    parser.add_argument("--user-id", default=os.environ.get("USER_ID", "anonymous"),
                        help="employee ID or identifier used for archiving")
    parser.add_argument("--user-name", default=os.environ.get("USER_NAME", "anonymous"),
                        help="user name used for archiving")
    parser.add_argument("--report-dir", default=os.path.join(PROJECT_ROOT, "reports"),
                        help="directory where JSON score reports are archived")
    parser.add_argument("--no-report", action="store_true",
                        help="do not archive the score report to a file")
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    exit_code = 0

    if args.command in ("all", "demo"):
        exit_code |= run_demo()

    if args.command in ("all", "test"):
        exit_code |= run_tests()

    if args.command in ("all", "score"):
        output_dir = None if args.no_report else args.report_dir
        scorer.run_scoring(user_id=args.user_id, user_name=args.user_name,
                           output_dir=output_dir, tests_dir=TESTS_DIR)

    return 1 if exit_code else 0


if __name__ == "__main__":
    sys.exit(main())
