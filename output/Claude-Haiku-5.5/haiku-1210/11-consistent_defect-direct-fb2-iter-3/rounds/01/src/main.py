"""Command-line entry point.

Usage (from the project root):
    python src/main.py --employee-id E001 --name "Alice"
    python src/main.py --skip-demo --report-dir reports

Runs a demonstration of every utility function, then runs the unit tests and
produces a scored, identity-marked JSON report.
"""

import argparse
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import utils  # noqa: E402
from scoring import DEFAULT_REPORT_DIR, run_scoring  # noqa: E402


def run_demo():
    print("=== Demo: Data Processing Module ===")
    print("compare_numbers(3, 5)      ->", utils.compare_numbers(3, 5))
    print("compare_numbers(5, 5)      ->", utils.compare_numbers(5, 5))
    print("compare_numbers(7, 2.5)    ->", utils.compare_numbers(7, 2.5))

    data = [1, -2, 3, -4, 5]
    print("filter_data(positives)     ->", utils.filter_data(data, lambda x: x > 0))

    add10 = utils.create_adder(10)
    print("create_adder(10)(5)        ->", add10(5))

    print("extract_unique([1,2,2,3,1,4]) ->", utils.extract_unique([1, 2, 2, 3, 1, 4]))

    config = {"env": "dev", "nested": {"env": "dev", "items": ["dev", "prod"]}}
    print("recursive_replace(config)  ->",
          utils.recursive_replace(config, "dev", "prod"))

    print("batch_map_replace(list)    ->",
          utils.batch_map_replace(["a", "b", "c"], {"a": "A", "b": "B"}))
    print()


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="Data processing and automated testing platform."
    )
    parser.add_argument("--employee-id", "--id", dest="employee_id", default=None,
                        help="Employee ID used to mark the submission.")
    parser.add_argument("--name", default=None,
                        help="Submitter name used to mark the submission.")
    parser.add_argument("--report-dir", default=DEFAULT_REPORT_DIR,
                        help="Directory where the JSON report is archived.")
    parser.add_argument("--skip-demo", action="store_true",
                        help="Do not run the function demonstration.")
    parser.add_argument("--skip-tests", action="store_true",
                        help="Do not run the unit tests and scoring.")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    if not args.skip_demo:
        run_demo()

    if args.skip_tests:
        return 0

    report = run_scoring(
        employee_id=args.employee_id,
        name=args.name,
        report_dir=args.report_dir,
    )
    all_passed = report["total_passed"] == report["total_tests"] and report["total_tests"] > 0
    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
