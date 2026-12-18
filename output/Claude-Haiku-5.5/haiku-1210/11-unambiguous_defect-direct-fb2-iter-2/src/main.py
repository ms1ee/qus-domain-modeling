"""Command-line entry point.

Examples:
    python src/main.py                       # run demo, tests and scoring
    python src/main.py --test                # run only the unit tests
    python src/main.py --score --user-id E001 --name Alice
    python src/main.py --demo
"""

import argparse
import os
import sys
import unittest

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(SRC_DIR)
TESTS_DIR = os.path.join(ROOT_DIR, "tests")

if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import utils  # noqa: E402
import score  # noqa: E402


def run_demo():
    print("--- Demo: Data Processing Module ---")
    print("compare_numbers(3, 5) ->", utils.compare_numbers(3, 5))
    print("compare_numbers(5, 5) ->", utils.compare_numbers(5, 5))
    print("compare_numbers(7, 5) ->", utils.compare_numbers(7, 5))
    print(
        "filter_data([1, 2, 3, 4], lambda x: x % 2 == 0) ->",
        utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0),
    )
    add_five = utils.create_adder(5)
    print("create_adder(5)(10) ->", add_five(10))
    print(
        "extract_unique(['a', 'b', 'a', 'c', 'b']) ->",
        utils.extract_unique(["a", "b", "a", "c", "b"]),
    )
    template = {"name": "{x}", "items": ["{x}", "keep"], "nested": {"v": "{x}"}}
    print(
        "recursive_replace(template, '{x}', 'VALUE') ->",
        utils.recursive_replace(template, "{x}", "VALUE"),
    )
    print(
        "batch_map_replace(['cat', 'dog', 'bird'], {'cat': 'kitty', 'dog': 'puppy'}) ->",
        utils.batch_map_replace(["cat", "dog", "bird"], {"cat": "kitty", "dog": "puppy"}),
    )
    print()


def run_tests():
    print("--- Unit Tests ---")
    loader = unittest.TestLoader()
    suite = loader.discover(
        start_dir=TESTS_DIR, pattern="test_*.py", top_level_dir=TESTS_DIR
    )
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    print()
    return 0 if result.wasSuccessful() else 1


def build_parser():
    parser = argparse.ArgumentParser(
        description="Data processing and automated testing platform."
    )
    parser.add_argument("--user-id", default=None, help="Employee ID or user identifier")
    parser.add_argument("--name", default=None, help="User name")
    parser.add_argument("--demo", action="store_true", help="Run the functional demo")
    parser.add_argument("--test", action="store_true", help="Run the unit tests")
    parser.add_argument("--score", action="store_true", help="Run tests and compute score")
    parser.add_argument(
        "--output-dir",
        default=score.DEFAULT_OUTPUT_DIR,
        help="Directory for archived score reports",
    )
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    run_all = not (args.demo or args.test or args.score)

    print("=" * 60)
    print("Data Processing & Automated Testing Platform")
    print(f"User ID: {args.user_id or '-'}    Name: {args.name or '-'}")
    print("=" * 60)

    status = 0
    if run_all or args.demo:
        run_demo()
    if run_all or args.test:
        rc = run_tests()
        status = status or rc
    if run_all or args.score:
        report = score.evaluate(TESTS_DIR)
        print(score.format_report(report, args.user_id, args.name))
        path = score.save_report(report, args.output_dir, args.user_id, args.name)
        print(f"Report saved to: {path}")
    return status


if __name__ == "__main__":
    sys.exit(main())
