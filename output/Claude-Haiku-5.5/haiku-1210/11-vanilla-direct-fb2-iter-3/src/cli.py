"""Command-line entry point for the data processing and testing platform.

Examples:
    python src/cli.py --employee-id 1001 --name "Alice"
    python src/cli.py --employee-id 1001 --name "Alice" --run-tests
    python src/cli.py --demo
    python src/cli.py --employee-id 1001 --json-report results/1001.json
"""

import argparse
import os
import sys
import unittest

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import utils  # noqa: E402
from scoring import (  # noqa: E402
    ROOT_DIR,
    TESTS_DIR,
    format_report,
    run_scoring,
    save_report,
)


def run_demo():
    """Print a short demonstration of every data processing function."""
    print("Demo of data processing functions")
    print("-" * 40)
    print("compare_numbers(3, 5)        =", utils.compare_numbers(3, 5))
    print("compare_numbers(5, 5)        =", utils.compare_numbers(5, 5))
    print("compare_numbers(7, 5)        =", utils.compare_numbers(7, 5))
    print("filter_data([1,2,3,4], even) =", utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))
    add10 = utils.create_adder(10)
    print("create_adder(10)(5)          =", add10(5))
    print("extract_unique([3,1,3,2,1])  =", utils.extract_unique([3, 1, 3, 2, 1]))
    template = {"env": "{ENV}", "items": ["{ENV}", "x"], "nested": {"k": "{ENV}"}}
    print("recursive_replace(template)  =", utils.recursive_replace(template, "{ENV}", "prod"))
    print("batch_map_replace(['a','b'])  =", utils.batch_map_replace(["a", "b"], {"a": "A", "b": "B"}))
    return 0


def run_tests_verbose():
    """Run the unit tests with verbose output. Returns 0 on success, 1 otherwise."""
    if not os.path.isdir(TESTS_DIR):
        print("No tests directory found:", TESTS_DIR)
        return 1
    suite = unittest.TestLoader().discover(
        start_dir=TESTS_DIR, pattern="test*.py", top_level_dir=TESTS_DIR
    )
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


def build_parser():
    parser = argparse.ArgumentParser(
        description="Local data processing and automated testing platform."
    )
    parser.add_argument("--employee-id", "--user-id", dest="employee_id", default=None,
                        help="Employee ID or user identity used to mark the submission.")
    parser.add_argument("--name", default=None, help="Name of the submitter.")
    parser.add_argument("--run-tests", action="store_true",
                        help="Run the unit tests with verbose output only.")
    parser.add_argument("--demo", action="store_true",
                        help="Print a demonstration of the data processing functions.")
    parser.add_argument("--json-report", default=None, metavar="PATH",
                        help="Save the scoring result as JSON to PATH.")
    parser.add_argument("--no-score", action="store_true",
                        help="Skip scoring and only run the requested actions.")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    print(f"Project root : {ROOT_DIR}")
    print(f"Employee ID  : {args.employee_id or '-'}")
    print(f"Name         : {args.name or '-'}")
    print()

    exit_code = 0

    if args.demo:
        exit_code |= run_demo()
        print()

    if args.run_tests:
        exit_code |= run_tests_verbose()
        print()

    if not args.no_score and not args.run_tests:
        report = run_scoring(employee_id=args.employee_id, name=args.name)
        print(format_report(report))
        if args.json_report:
            save_report(report, args.json_report)
            print(f"JSON report saved to: {args.json_report}")
        if not report["all_passed"]:
            exit_code |= 1
    elif args.json_report and args.run_tests:
        report = run_scoring(employee_id=args.employee_id, name=args.name)
        save_report(report, args.json_report)
        print(f"JSON report saved to: {args.json_report}")

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
