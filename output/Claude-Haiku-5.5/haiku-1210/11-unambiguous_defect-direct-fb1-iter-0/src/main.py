"""Command-line entry point.

Examples:
    python src/main.py --demo
    python src/main.py --test --user-id E1001 --name Alice
    python src/main.py --score --user-id E1001 --name Alice --output report.json
    python src/main.py --all --user-id E1001 --name Alice
"""

import argparse
import datetime
import json
import os
import sys
import unittest

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(ROOT_DIR, "src")
TESTS_DIR = os.path.join(ROOT_DIR, "tests")

if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import utils  # noqa: E402


def print_identity(user_id, name):
    """Print the submitter identity banner."""
    print("=" * 60)
    print("Data Processing Platform")
    print(f"Time      : {datetime.datetime.now().isoformat(timespec='seconds')}")
    print(f"User ID   : {user_id or '<not specified>'}")
    print(f"Name      : {name or '<not specified>'}")
    print("=" * 60)


def run_demo():
    """Demonstrate every public function."""
    print("compare_numbers(1, 2) ->", utils.compare_numbers(1, 2))
    print("compare_numbers(2, 2) ->", utils.compare_numbers(2, 2))
    print("compare_numbers(3, 2) ->", utils.compare_numbers(3, 2))
    print("filter_data([1,2,3,4], lambda x: x % 2 == 0) ->",
          utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))
    add5 = utils.create_adder(5)
    print("create_adder(5)(10) ->", add5(10))
    print("extract_unique([3,1,3,2,1]) ->", utils.extract_unique([3, 1, 3, 2, 1]))
    print("recursive_replace({'a': [1, {'b': 1}]}, 1, 9) ->",
          utils.recursive_replace({"a": [1, {"b": 1}]}, 1, 9))
    print("batch_map_replace(['cat', 'dog'], {'cat': 'feline'}) ->",
          utils.batch_map_replace(["cat", "dog"], {"cat": "feline"}))
    return 0


def run_tests():
    """Run the unit tests in tests/ and return True if all passed."""
    if not os.path.isdir(TESTS_DIR):
        print("No tests directory found.")
        return False
    suite = unittest.defaultTestLoader.discover(TESTS_DIR, pattern="test_*.py",
                                                top_level_dir=ROOT_DIR)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return result.wasSuccessful()


def run_score(user_id, name, output):
    """Run the local scoring script."""
    import score  # local module in src/
    return score.run_score(user_id=user_id, name=name, output=output)


def build_parser():
    parser = argparse.ArgumentParser(description="Data processing and testing platform")
    parser.add_argument("--user-id", dest="user_id", default=None,
                        help="Employee ID of the submitter")
    parser.add_argument("--name", default=None, help="Name of the submitter")
    parser.add_argument("--demo", action="store_true", help="Run function demonstrations")
    parser.add_argument("--test", action="store_true", help="Run unit tests")
    parser.add_argument("--score", action="store_true", help="Run local scoring")
    parser.add_argument("--all", action="store_true", help="Run demo, tests and scoring")
    parser.add_argument("--output", default=None,
                        help="Optional JSON file to archive the score report")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if not (args.demo or args.test or args.score or args.all):
        parser.print_help()
        return 0

    print_identity(args.user_id, args.name)
    exit_code = 0

    if args.demo or args.all:
        run_demo()

    if args.test or args.all:
        if not run_tests():
            exit_code = 1

    if args.score or args.all:
        status = run_score(args.user_id, args.name, args.output)
        if status != 0:
            exit_code = 1

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
