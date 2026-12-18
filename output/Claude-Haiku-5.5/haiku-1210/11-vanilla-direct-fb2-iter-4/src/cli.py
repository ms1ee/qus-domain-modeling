"""Command-line entry point: run demo, run all tests and produce local scores."""

import argparse
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from src import utils  # noqa: E402
from src.scoring import run_evaluation  # noqa: E402


def run_demo():
    """Execute every data processing function with sample inputs and print results."""
    print("== compare_numbers ==")
    print(utils.compare_numbers(1, 2), utils.compare_numbers(2, 2), utils.compare_numbers(3, 2))

    print("== filter_data ==")
    print(utils.filter_data([1, -2, 3, -4], lambda x: x > 0))

    print("== create_adder ==")
    add10 = utils.create_adder(10)
    print(add10(5))

    print("== extract_unique ==")
    print(utils.extract_unique(["u1", "u2", "u1", "u3", "u2"]))

    print("== recursive_replace ==")
    print(utils.recursive_replace({"a": [1, 2, {"b": 2}], "c": 3}, 2, 20))

    print("== batch_map_replace ==")
    print(utils.batch_map_replace(["red", ["green", "blue"]], {"red": "R", "green": "G"}))


def build_parser():
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description="Data processing platform: demo, unit tests and local scoring.",
    )
    parser.add_argument("--id", dest="user_id", default=None, help="User identity, e.g. employee ID")
    parser.add_argument("--name", dest="name", default=None, help="User name")
    parser.add_argument("--tests-dir", default=os.path.join(_ROOT, "tests"),
                        help="Directory containing unit tests")
    parser.add_argument("--report-dir", default=os.path.join(_ROOT, "reports"),
                        help="Directory to archive score reports")
    parser.add_argument("--demo", action="store_true", help="Run the function demo first")
    parser.add_argument("--skip-tests", action="store_true", help="Do not run tests/scoring")
    parser.add_argument("-v", "--verbose", action="store_true", help="Print detailed test output")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.demo:
        run_demo()
    if args.skip_tests:
        return 0
    if not os.path.isdir(args.tests_dir):
        print(f"Tests directory not found: {args.tests_dir}", file=sys.stderr)
        return 1
    summary = run_evaluation(
        tests_dir=args.tests_dir,
        report_dir=args.report_dir,
        user_id=args.user_id,
        name=args.name,
        verbose=args.verbose,
    )
    return 0 if summary["successful"] else 1


if __name__ == "__main__":
    sys.exit(main())
