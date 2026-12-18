"""Command-line entry point.

Executes the data processing functions with a demonstration, then runs the
automated tests and prints the local score report. A single command runs
everything:

    python -m src.cli --employee-id E001 --name "Alice"

Options:
    --employee-id   Identity marker (employee ID) for result archiving
    --name          User name for result archiving
    --tests-dir     Directory with test_*.py files (default: <project>/tests)
    --report        Optional path to save the JSON report
    --skip-demo     Skip the function demonstration
    --skip-tests    Skip running tests and scoring
"""

import argparse
import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

import utils  # noqa: E402
import scoring  # noqa: E402


def run_demo():
    """Print examples of every data processing function."""
    print("-" * 60)
    print("Data Processing Demonstration")
    print("-" * 60)
    print("compare_numbers(3, 5)           ->", utils.compare_numbers(3, 5))
    print("filter_data([1,2,3,4], even)    ->", utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))
    print("create_adder(10)(5)             ->", utils.create_adder(10)(5))
    print("extract_unique([3,1,3,2,1])     ->", utils.extract_unique([3, 1, 3, 2, 1]))
    nested = {"a": [1, {"b": 1}], "c": (1, 2)}
    print("recursive_replace(nested,1,99)  ->", utils.recursive_replace(nested, 1, 99))
    print("batch_map_replace(['x','y'],..) ->", utils.batch_map_replace(["x", "y"], {"x": "X", "y": "Y"}))
    print("-" * 60)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Data processing and automated testing platform."
    )
    parser.add_argument("--employee-id", "--user-id", dest="employee_id", default=None,
                        help="Employee ID or other identity marker")
    parser.add_argument("--name", default=None, help="User name")
    parser.add_argument("--tests-dir", default=scoring.DEFAULT_TESTS_DIR,
                        help="Directory containing test_*.py files")
    parser.add_argument("--report", default=None, help="Path to save the JSON report")
    parser.add_argument("--skip-demo", action="store_true", help="Skip the function demonstration")
    parser.add_argument("--skip-tests", action="store_true", help="Skip running tests and scoring")
    args = parser.parse_args(argv)

    print(f"Submission by: {args.employee_id or '-'} / {args.name or '-'}")

    if not args.skip_demo:
        run_demo()

    if args.skip_tests:
        return 0

    scoring_argv = ["--tests-dir", args.tests_dir]
    if args.employee_id:
        scoring_argv += ["--user-id", args.employee_id]
    if args.name:
        scoring_argv += ["--name", args.name]
    if args.report:
        scoring_argv += ["--json", args.report]
    return scoring.main(scoring_argv)


if __name__ == "__main__":
    sys.exit(main())
