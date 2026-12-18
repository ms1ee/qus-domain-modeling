"""Command-line entry point for the data processing and testing platform.

Usage examples:
    python src/main.py --user-id E1001 --name Alice
    python src/main.py --user-id E1001 --name Alice --demo-only
    python src/main.py --user-id E1001 --tests-only
"""

import argparse
import datetime as _dt
import os
import sys
import unittest

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
_PROJECT_DIR = os.path.dirname(_SRC_DIR)
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)
if _PROJECT_DIR not in sys.path:
    sys.path.insert(0, _PROJECT_DIR)

from utils import (  # noqa: E402
    batch_map_replace,
    compare_numbers,
    create_adder,
    extract_unique,
    filter_data,
    recursive_replace,
)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="Local data processing and automated testing platform."
    )
    parser.add_argument("--user-id", default="anonymous",
                        help="Employee ID or user identifier for result archiving.")
    parser.add_argument("--name", default="unknown",
                        help="Name of the submitter.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--demo-only", action="store_true",
                      help="Only run the function demonstrations.")
    mode.add_argument("--tests-only", action="store_true",
                      help="Only run the unit tests.")
    mode.add_argument("--score-only", action="store_true",
                      help="Only run the local scoring script.")
    return parser.parse_args(argv)


def run_demo():
    print("== Demonstration ==")
    print("compare_numbers(3, 5) =", compare_numbers(3, 5))
    print("compare_numbers(5, 5) =", compare_numbers(5, 5))
    print("filter_data([1, 2, 3, 4], lambda x: x % 2 == 0) =",
          filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))
    add_ten = create_adder(10)
    print("create_adder(10)(5) =", add_ten(5))
    print("extract_unique([3, 1, 3, 2, 1]) =", extract_unique([3, 1, 3, 2, 1]))
    print("recursive_replace({'a': [1, 'x', {'b': 'x'}]}, 'x', 'y') =",
          recursive_replace({"a": [1, "x", {"b": "x"}]}, "x", "y"))
    print("batch_map_replace(['cat', 'dog'], {'cat': 'feline'}) =",
          batch_map_replace(["cat", "dog"], {"cat": "feline"}))
    print()


def run_tests():
    print("== Unit Tests ==")
    tests_dir = os.path.join(_PROJECT_DIR, "tests")
    if not os.path.isdir(tests_dir):
        print("No tests directory found.")
        return False
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=tests_dir, top_level_dir=_PROJECT_DIR)
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    print()
    return result.wasSuccessful()


def run_scoring(user_id, name):
    import scoring  # noqa: WPS433 (local import to keep startup light)
    return scoring.run_score(user_id, name)


def main(argv=None):
    args = parse_args(argv)
    print(f"Submitter: {args.name} (ID: {args.user_id})")
    print(f"Time: {_dt.datetime.now().isoformat(timespec='seconds')}")
    print()

    ok = True
    if args.score_only:
        ok = run_scoring(args.user_id, args.name) is not None
    elif args.tests_only:
        ok = run_tests()
    elif args.demo_only:
        run_demo()
    else:
        run_demo()
        ok = run_tests()
        run_scoring(args.user_id, args.name)

    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
