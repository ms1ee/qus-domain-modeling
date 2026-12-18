"""Command-line entry point.

Examples:
    python -m src.cli all --id E001 --name "Alice"
    python -m src.cli demo
    python -m src.cli test
    python -m src.cli score --id E001 --name "Alice"
"""

import argparse
import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src import utils  # noqa: E402
from src.scoring import TESTS_DIR, REPORTS_DIR, run_scoring  # noqa: E402


def run_demo():
    """Demonstrate every data processing function."""
    print("compare_numbers(1, 2)  ->", utils.compare_numbers(1, 2))
    print("compare_numbers(2, 2)  ->", utils.compare_numbers(2, 2))
    print("compare_numbers(3, 2)  ->", utils.compare_numbers(3, 2))
    print("filter_data([1,2,3,4], even) ->",
          utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))
    add5 = utils.create_adder(5)
    print("create_adder(5)(10)    ->", add5(10))
    print("extract_unique([3,1,3,2,1]) ->", utils.extract_unique([3, 1, 3, 2, 1]))
    config = {"env": "${ENV}", "items": ["${ENV}", "x"], "nested": {"k": "${ENV}"}}
    print("recursive_replace(config) ->",
          utils.recursive_replace(config, "${ENV}", "prod"))
    print("batch_map_replace(['a','b','c'], {'a':'A','c':'C'}) ->",
          utils.batch_map_replace(["a", "b", "c"], {"a": "A", "c": "C"}))
    return 0


def run_tests():
    """Run all unit tests in the tests/ directory and return 0 on success."""
    suite = unittest.defaultTestLoader.discover(
        start_dir=str(TESTS_DIR), top_level_dir=str(PROJECT_ROOT))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


def build_parser():
    parser = argparse.ArgumentParser(
        prog="python -m src.cli",
        description="Data processing and automated testing platform.")
    parser.add_argument("--id", dest="user_id", default=None,
                        help="Employee ID used for identity marking.")
    parser.add_argument("--name", dest="user_name", default=None,
                        help="User name used for identity marking.")
    parser.add_argument("--no-save", action="store_true",
                        help="Do not archive the score report to disk.")
    sub = parser.add_subparsers(dest="command")
    sub.required = False
    sub.add_parser("demo", help="Run demonstration of all functions.")
    sub.add_parser("test", help="Run all unit tests.")
    sub.add_parser("score", help="Run tests and print/archive the score report.")
    sub.add_parser("all", help="Run demo, tests and scoring in sequence.")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    command = args.command or "all"
    identity = {"id": args.user_id, "name": args.user_name}
    if args.user_id or args.user_name:
        print(f"Submitter: id={args.user_id or '-'} name={args.user_name or '-'}")

    exit_code = 0
    if command in ("demo", "all"):
        exit_code |= run_demo()
    if command in ("test", "all"):
        exit_code |= run_tests()
    if command in ("score", "all"):
        run_scoring(identity=identity, tests_dir=TESTS_DIR,
                    reports_dir=REPORTS_DIR, save=not args.no_save)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
