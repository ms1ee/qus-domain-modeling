"""Command-line entry point.

Usage examples:
    python src/main.py                       # demo + tests + score (all)
    python src/main.py --test                # only run unit tests
    python src/main.py --score --user-id E001 --user-name Alice
    python src/main.py --score --user-id E001 --archive reports/E001.json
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
from scoring import run_scoring, format_report, archive_report  # noqa: E402


def run_demo(user_id, user_name):
    """Execute every data processing function with sample inputs."""
    print("Demo by %s (%s)" % (user_name, user_id))
    print("compare_numbers(3, 5)            ->", utils.compare_numbers(3, 5))
    print("filter_data([1,2,3,4], even)     ->",
          utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))
    add10 = utils.create_adder(10)
    print("create_adder(10)(5)              ->", add10(5))
    print("extract_unique([3,1,3,2,1])      ->", utils.extract_unique([3, 1, 3, 2, 1]))
    print("recursive_replace(nested, 'a', 'A') ->",
          utils.recursive_replace({"k": ["a", {"x": "a"}], "y": "b"}, "a", "A"))
    print("batch_map_replace(['cat','dog'], map) ->",
          utils.batch_map_replace(["cat", "dog", "fish"],
                                  {"cat": "feline", "dog": "canine"}))
    print()


def run_tests():
    """Discover and run unit tests in tests/ with verbose output."""
    if not os.path.isdir(TESTS_DIR):
        print("No tests directory found at %s" % TESTS_DIR)
        return False
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=TESTS_DIR, top_level_dir=TESTS_DIR)
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    return result.wasSuccessful()


def build_parser():
    parser = argparse.ArgumentParser(
        description="Data processing and automated testing platform.")
    parser.add_argument("--demo", action="store_true", help="run function demo")
    parser.add_argument("--test", action="store_true", help="run unit tests")
    parser.add_argument("--score", action="store_true", help="run scoring report")
    parser.add_argument("--user-id", default="anonymous",
                        help="employee ID or identifier for result archiving")
    parser.add_argument("--user-name", default="anonymous",
                        help="user name for result archiving")
    parser.add_argument("--archive", metavar="PATH",
                        help="write the score report as JSON to PATH")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    run_all = not (args.demo or args.test or args.score)
    ok = True

    if args.demo or run_all:
        run_demo(args.user_id, args.user_name)

    if args.test or run_all:
        ok = run_tests() and ok
        print()

    if args.score or run_all:
        report = run_scoring(TESTS_DIR, user_id=args.user_id, user_name=args.user_name)
        print(format_report(report))
        if args.archive:
            path = archive_report(report, args.archive)
            print("Report archived to %s" % path)
        if report["total"]["failed"] > 0:
            ok = False

    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
