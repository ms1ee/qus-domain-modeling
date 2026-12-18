"""Command-line entry point for the data processing and testing platform.

Examples:
    python src/main.py --user-id E001 --name Alice demo
    python src/main.py --user-id E001 --name Alice test
    python src/main.py --user-id E001 --name Alice score --report score.json
    python src/main.py --user-id E001 --name Alice all
"""

import argparse
import os
import sys
import unittest

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import utils  # noqa: E402
import score  # noqa: E402


def cmd_demo(args):
    print(f"[{args.user_id or '-'} / {args.name or '-'}] Function demonstration")
    print("compare_numbers(3, 5)            ->", utils.compare_numbers(3, 5))
    print("compare_numbers(5, 5)            ->", utils.compare_numbers(5, 5))
    print("compare_numbers(7, 5)            ->", utils.compare_numbers(7, 5))
    print("filter_data([1,2,3,4], even)     ->",
          utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))
    add10 = utils.create_adder(10)
    print("create_adder(10)(5)              ->", add10(5))
    print("extract_unique([3,1,3,2,1])      ->", utils.extract_unique([3, 1, 3, 2, 1]))
    print("recursive_replace({'a':[1,{'b':1}]}, 1, 9)  ->",
          utils.recursive_replace({"a": [1, {"b": 1}]}, 1, 9))
    print("batch_map_replace(['cat','dog'], {'cat':'kitten'}) ->",
          utils.batch_map_replace(["cat", "dog"], {"cat": "kitten"}))
    return 0


def cmd_test(args):
    tests_dir = score.TESTS_DIR
    if not os.path.isdir(tests_dir):
        print(f"Tests directory not found: {tests_dir}")
        return 1
    print(f"[{args.user_id or '-'} / {args.name or '-'}] Running unit tests")
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=tests_dir, top_level_dir=tests_dir)
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    return 0 if result.wasSuccessful() else 1


def cmd_score(args):
    report = score.run_scoring(
        user_id=args.user_id,
        name=args.name,
        report_path=args.report,
        verbose=True,
    )
    return 0 if report["total_score"] == 100.0 else 1


def cmd_all(args):
    rc = cmd_demo(args)
    print()
    rc_test = cmd_test(args)
    print()
    rc_score = cmd_score(args)
    return 0 if (rc == 0 and rc_test == 0 and rc_score == 0) else 1


def build_parser():
    parser = argparse.ArgumentParser(
        description="Localized data processing and automated testing platform."
    )
    parser.add_argument("--user-id", dest="user_id", default=None,
                        help="Employee ID or other user identifier")
    parser.add_argument("--name", dest="name", default=None,
                        help="User name for result archiving")

    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("demo", help="Show example usage of all utility functions")
    sub.add_parser("test", help="Run all unit tests in tests/")

    p_score = sub.add_parser("score", help="Run tests and produce a score report")
    p_score.add_argument("--report", default=score.DEFAULT_REPORT,
                         help="Path of the JSON report to write (empty to skip)")

    sub.add_parser("all", help="Run demo, tests and scoring in one command")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    handlers = {
        "demo": cmd_demo,
        "test": cmd_test,
        "score": cmd_score,
        "all": cmd_all,
    }
    return handlers[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
