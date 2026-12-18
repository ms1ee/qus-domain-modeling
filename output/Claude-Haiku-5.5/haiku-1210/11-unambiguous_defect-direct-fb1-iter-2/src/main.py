"""Command-line entry point.

Usage:
    python -m src.main [--user-id ID] [--name NAME] [--mode MODE] [--report PATH]

Modes:
    demo  - run demonstrations of every data processing function
    test  - run all unit tests in tests/ (verbose)
    score - run tests and produce a score report
    all   - demo followed by score (default)
"""

import argparse
import os
import sys
import unittest

from src import utils
from src.scoring import run_scoring, _ensure_paths, TESTS_DIR


def run_demo(stream=None):
    stream = stream or sys.stdout
    print("== Data Processing Demo ==", file=stream)
    print("compare_numbers(1, 2)        =", utils.compare_numbers(1, 2), file=stream)
    print("compare_numbers(3, 3)        =", utils.compare_numbers(3, 3), file=stream)
    print("compare_numbers(5.5, 2)      =", utils.compare_numbers(5.5, 2), file=stream)
    print("filter_data([1..10], even)   =",
          utils.filter_data(range(1, 11), lambda x: x % 2 == 0), file=stream)
    add5 = utils.create_adder(5)
    print("create_adder(5)(10)          =", add5(10), file=stream)
    print("extract_unique([3,1,3,2,1])  =",
          utils.extract_unique([3, 1, 3, 2, 1]), file=stream)
    print("recursive_replace(nested)    =",
          utils.recursive_replace({"a": [1, "x", {"b": "x"}]}, "x", "y"), file=stream)
    print("batch_map_replace(list)      =",
          utils.batch_map_replace(["cat", "dog", "bird"],
                                  {"cat": "feline", "dog": "canine"}), file=stream)
    return 0


def run_tests(stream=None):
    _ensure_paths()
    loader = unittest.TestLoader()
    if not os.path.isdir(TESTS_DIR):
        print("No tests directory found.", file=stream or sys.stdout)
        return 1
    suite = loader.discover(start_dir=TESTS_DIR, pattern="test*.py",
                            top_level_dir=TESTS_DIR)
    result = unittest.TextTestRunner(stream=stream or sys.stdout, verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Localized data processing and automated testing platform.")
    parser.add_argument("--user-id", dest="user_id", default=None,
                        help="Employee ID or other identifier")
    parser.add_argument("--name", dest="user_name", default=None,
                        help="User name")
    parser.add_argument("--mode", choices=["demo", "test", "score", "all"],
                        default="all", help="Operation mode (default: all)")
    parser.add_argument("--report", default=None,
                        help="Path to write the JSON score report")
    args = parser.parse_args(argv)

    print(f"Submitter: id={args.user_id or '-'} name={args.user_name or '-'}")

    exit_code = 0
    if args.mode in ("demo", "all"):
        exit_code |= run_demo()
    if args.mode == "test":
        exit_code |= run_tests()
    if args.mode in ("score", "all"):
        _ensure_paths()
        report = run_scoring(args.user_id, args.user_name, args.report)
        perfect = report["modules"] and all(
            m["passed"] == m["total"] for m in report["modules"].values())
        exit_code |= 0 if perfect else 1
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
