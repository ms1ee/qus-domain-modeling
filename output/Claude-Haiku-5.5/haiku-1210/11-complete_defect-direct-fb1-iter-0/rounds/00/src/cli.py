"""Command-line entry point: one-click execution, testing and scoring."""

import argparse
import os
import sys
import unittest
from datetime import datetime

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from src import scoring  # noqa: E402
from src.utils import (  # noqa: E402
    batch_map_replace,
    compare_numbers,
    create_adder,
    extract_unique,
    filter_data,
    recursive_replace,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description="Localized data processing and automated testing platform.",
    )
    parser.add_argument("--employee-id", "--id", dest="employee_id", default=None,
                        help="Employee ID used to identify the submission.")
    parser.add_argument("--name", default=None,
                        help="Name of the submitter.")
    parser.add_argument("--skip-demo", action="store_true",
                        help="Do not run the demonstration of the functions.")
    parser.add_argument("--skip-tests", action="store_true",
                        help="Do not run the unit tests.")
    parser.add_argument("--score", action="store_true",
                        help="Print the local score report.")
    parser.add_argument("--report", default=None, metavar="PATH",
                        help="Save the score report as JSON to PATH (implies --score).")
    parser.add_argument("-v", "--verbose", action="store_true",
                        help="Verbose test output.")
    return parser


def run_demo() -> None:
    """Execute every data processing function with sample data."""
    print("--- Data processing demo ---")
    print("compare_numbers(3, 5) =", compare_numbers(3, 5))
    print("compare_numbers(5, 5) =", compare_numbers(5, 5))
    print("filter_data([1, -2, 3, -4], lambda x: x > 0) =",
          filter_data([1, -2, 3, -4], lambda x: x > 0))
    add_ten = create_adder(10)
    print("create_adder(10)(5) =", add_ten(5))
    print("extract_unique(['u1', 'u2', 'u1', 'u3', 'u2']) =",
          extract_unique(["u1", "u2", "u1", "u3", "u2"]))
    template = {"env": "{{x}}", "nested": ["{{x}}", {"k": "{{x}}"}]}
    print("recursive_replace(template, '{{x}}', 'prod') =",
          recursive_replace(template, "{{x}}", "prod"))
    print("batch_map_replace(['cat', 'dog', 'bird'], {('cat', 'dog'): 'pet', 'bird': 'fowl'}) =",
          batch_map_replace(["cat", "dog", "bird"], {("cat", "dog"): "pet", "bird": "fowl"}))
    print("--- End of demo ---")


def run_unit_tests(verbosity: int = 1) -> unittest.TestResult:
    """Discover and run all tests under tests/."""
    if not os.path.isdir(TESTS_DIR):
        print(f"No tests directory found at {TESTS_DIR}")
        suite = unittest.TestSuite()
    else:
        suite = unittest.TestLoader().discover(start_dir=TESTS_DIR, top_level_dir=TESTS_DIR)
    runner = unittest.TextTestRunner(verbosity=verbosity)
    return runner.run(suite)


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    identity = {
        "employee_id": args.employee_id,
        "name": args.name,
        "submitted_at": datetime.now().isoformat(timespec="seconds"),
    }
    print("=" * 60)
    print("Data Processing & Testing Platform")
    for key, value in identity.items():
        if value is not None:
            print(f"{key}: {value}")
    print("=" * 60)

    exit_code = 0

    if not args.skip_demo:
        run_demo()

    if not args.skip_tests:
        verbosity = 2 if args.verbose else 1
        result = run_unit_tests(verbosity=verbosity)
        if not result.wasSuccessful():
            exit_code = 1

    if args.score or args.report:
        report = scoring.build_report(TESTS_DIR)
        print(scoring.format_report(report, identity))
        if args.report:
            scoring.save_report(report, args.report, identity)
            print(f"Report saved to {args.report}")

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
