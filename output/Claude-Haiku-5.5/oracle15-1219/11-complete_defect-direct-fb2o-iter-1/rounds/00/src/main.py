"""Command-line entry point for the data processing and testing platform.

Examples:
    python src/main.py                         # run demo, tests and score
    python src/main.py --user-id E001 --name Alice test
    python src/main.py --user-id E001 score --output reports/e001.json
    python src/main.py run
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
import scorer  # noqa: E402


def build_parser():
    parser = argparse.ArgumentParser(
        prog="dataplatform",
        description="Local data processing and automated testing platform.",
    )
    parser.add_argument("--user-id", dest="user_id", default=None,
                        help="Employee ID or other user identifier for archiving.")
    parser.add_argument("--name", dest="name", default=None,
                        help="User name for result archiving.")

    sub = parser.add_subparsers(dest="command")
    sub.add_parser("run", help="Run a demonstration of all data processing functions.")
    sub.add_parser("test", help="Run all unit tests in the tests/ directory.")
    score_p = sub.add_parser("score", help="Run tests and output the local score.")
    score_p.add_argument("--output", default=None,
                         help="Path of a JSON file to archive the score report.")
    all_p = sub.add_parser("all", help="Run demo, tests and score (default).")
    all_p.add_argument("--output", default=None,
                       help="Path of a JSON file to archive the score report.")
    return parser


def run_demo():
    """Print examples of every data processing function."""
    print("=== Data Processing Demo ===")
    print("compare_numbers(3, 5)          ->", utils.compare_numbers(3, 5))
    print("compare_numbers(5, 5)          ->", utils.compare_numbers(5, 5))
    print("compare_numbers(7.5, 2)        ->", utils.compare_numbers(7.5, 2))

    data = [1, 5, 10, 15, 20]
    print("filter_data(>=10)              ->",
          utils.filter_data(data, lambda x: x >= 10))

    add_ten = utils.create_adder(10)
    print("create_adder(10)(5)            ->", add_ten(5))

    print("extract_unique([3,1,3,2,1])    ->",
          utils.extract_unique([3, 1, 3, 2, 1]))

    config = {"host": "{env}", "nested": ["{env}", {"env": "{env}"}]}
    print("recursive_replace(config)      ->",
          utils.recursive_replace(config, "{env}", "prod"))

    labels = {"status": ["A", "B", "C"], "code": "B"}
    print("batch_map_replace(labels)      ->",
          utils.batch_map_replace(labels, {("A", "B"): "AB", "C": "Z"}))
    print("=== End of Demo ===")
    return 0


def run_tests():
    """Discover and run all unit tests. Returns 0 on success, 1 otherwise."""
    if not os.path.isdir(TESTS_DIR):
        print("Tests directory not found: {}".format(TESTS_DIR))
        return 1
    suite = unittest.defaultTestLoader.discover(
        TESTS_DIR, pattern="test_*.py", top_level_dir=TESTS_DIR
    )
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


def print_identity(args):
    if args.user_id or args.name:
        print("User ID: {} | Name: {}".format(args.user_id or "-", args.name or "-"))


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    command = args.command or "all"
    output = getattr(args, "output", None)

    print_identity(args)

    exit_code = 0
    if command in ("run", "all"):
        exit_code |= run_demo()
    if command in ("test", "all"):
        exit_code |= run_tests()
    if command in ("score", "all"):
        scorer.run_score(user_id=args.user_id, name=args.name,
                         output=output, tests_dir=TESTS_DIR)
    return 1 if exit_code else 0


if __name__ == "__main__":
    sys.exit(main())
