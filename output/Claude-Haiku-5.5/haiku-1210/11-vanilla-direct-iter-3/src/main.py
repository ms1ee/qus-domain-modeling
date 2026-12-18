"""Command-line entry point.

Examples:
    python src/main.py --user-id E1001 --name Alice --all
    python src/main.py --test
    python src/main.py --score
    python src/main.py --demo
"""

import argparse
import os
import sys
import unittest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(PROJECT_ROOT, "src")
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")

if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import utils  # noqa: E402
import scoring  # noqa: E402


def build_parser():
    parser = argparse.ArgumentParser(
        description="Localized data processing and automated testing platform."
    )
    parser.add_argument("--user-id", dest="user_id", help="Employee ID or user identifier")
    parser.add_argument("--name", help="Submitter name")
    parser.add_argument("--test", action="store_true", help="Run all unit tests")
    parser.add_argument("--score", action="store_true", help="Run tests and print score report")
    parser.add_argument("--demo", action="store_true", help="Run a demonstration of all functions")
    parser.add_argument("--all", action="store_true", help="Run demo, tests and score report")
    return parser


def run_demo():
    print("compare_numbers(1, 2) =", utils.compare_numbers(1, 2))
    print("compare_numbers(2, 2) =", utils.compare_numbers(2, 2))
    print("compare_numbers(3, 2) =", utils.compare_numbers(3, 2))
    print("filter_data([1,2,3,4], even) =", utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))
    print("create_adder(5)(10) =", utils.create_adder(5)(10))
    print("extract_unique([3,1,3,2,1]) =", utils.extract_unique([3, 1, 3, 2, 1]))
    print(
        "recursive_replace({'a': [1, 'x', {'b': 'x'}]}, 'x', 'y') =",
        utils.recursive_replace({"a": [1, "x", {"b": "x"}]}, "x", "y"),
    )
    print(
        "batch_map_replace(['cat', 'dog'], {'cat': 'feline', 'dog': 'canine'}) =",
        utils.batch_map_replace(["cat", "dog"], {"cat": "feline", "dog": "canine"}),
    )


def run_tests():
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=TESTS_DIR, pattern="test_*.py", top_level_dir=TESTS_DIR)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return result.wasSuccessful()


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.user_id or args.name:
        print(f"Submission - user_id: {args.user_id or '-'}, name: {args.name or '-'}")

    ok = True
    if args.demo or args.all:
        run_demo()
    if args.test or args.all:
        ok = run_tests() and ok
    if args.score or args.all:
        scoring.main(user_id=args.user_id, name=args.name, tests_dir=TESTS_DIR)
    if not (args.demo or args.test or args.score or args.all):
        parser.print_help()
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
