"""Command-line entry point.

Usage examples (run from the project root):
    python src/main.py demo
    python src/main.py test
    python src/main.py score --employee-id E001 --name "Alice" --output reports/E001.json
    python src/main.py all --employee-id E001 --name "Alice"
"""

import argparse
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import unittest  # noqa: E402

import scoring  # noqa: E402
import utils  # noqa: E402

ROOT = os.path.dirname(_HERE)
DEFAULT_TESTS_DIR = os.path.join(ROOT, "tests")


def run_demo(employee_id=None, name=None):
    """Print example results of every data processing function."""
    print("=== Data Processing Demo ===")
    if employee_id or name:
        print(f"Submitted by: {employee_id or '-'} {name or ''}".rstrip())
    print("compare_numbers(3, 5)        ->", utils.compare_numbers(3, 5))
    print("compare_numbers(5, 5)        ->", utils.compare_numbers(5, 5))
    print("compare_numbers(7, 5)        ->", utils.compare_numbers(7, 5))
    print(
        "filter_data([1..6], even)    ->",
        utils.filter_data([1, 2, 3, 4, 5, 6], lambda x: x % 2 == 0),
    )
    add10 = utils.create_adder(10)
    print("create_adder(10)(5)          ->", add10(5))
    print(
        "extract_unique([1,2,2,3,1,4]) ->",
        utils.extract_unique([1, 2, 2, 3, 1, 4]),
    )
    print(
        "recursive_replace(nested)    ->",
        utils.recursive_replace(
            {"a": [1, 2, {"b": 2}], "c": 2, "d": "x"}, 2, 20
        ),
    )
    print(
        "batch_map_replace(list)      ->",
        utils.batch_map_replace(["red", "blue", "green"], {"red": "R", "blue": "B"}),
    )
    return 0


def run_tests(tests_dir=DEFAULT_TESTS_DIR):
    """Run unit tests with unittest discovery. Returns 0 on success, 1 otherwise."""
    if not os.path.isdir(tests_dir):
        print(f"tests directory not found: {tests_dir}")
        return 1
    suite = unittest.TestLoader().discover(
        start_dir=tests_dir, pattern="test*.py", top_level_dir=tests_dir
    )
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    return 0 if result.wasSuccessful() else 1


def build_parser():
    parser = argparse.ArgumentParser(
        description="Data processing and automated testing platform."
    )
    parser.add_argument(
        "command",
        nargs="?",
        default="all",
        choices=["demo", "test", "score", "all"],
        help="demo: run examples; test: run unit tests; "
        "score: run tests and print score; all: demo + score",
    )
    parser.add_argument("--employee-id", default=None, help="employee ID for identity marking")
    parser.add_argument("--name", default=None, help="user name for identity marking")
    parser.add_argument("--tests-dir", default=DEFAULT_TESTS_DIR, help="tests directory")
    parser.add_argument("--output", default=None, help="write score report as JSON to this path")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    exit_code = 0

    if args.command in ("demo", "all"):
        exit_code |= run_demo(args.employee_id, args.name)

    if args.command == "test":
        exit_code |= run_tests(args.tests_dir)

    if args.command in ("score", "all"):
        report = scoring.run_scoring(
            employee_id=args.employee_id, name=args.name, tests_dir=args.tests_dir
        )
        print(scoring.format_report(report))
        if args.output:
            scoring.write_report(report, args.output)
            print(f"Report written to {args.output}")

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
