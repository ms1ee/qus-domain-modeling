"""Command-line entry point of the data processing and testing platform.

Sub-commands:
    demo   Run example calls of every data processing function.
    test   Run all unit tests in the tests/ directory.
    score  Run tests and print/write the score report.
    all    Run demo, tests and score report in one go.

Examples:
    python src/main.py all --employee-id E001 --name "Alice"
    python src/main.py score --format json --output reports/alice.json
"""

import argparse
import os
import sys
import unittest

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")

for _path in (SRC_DIR, PROJECT_ROOT):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import utils  # noqa: E402
import scoring  # noqa: E402

PLATFORM_NAME = "Localized Data Processing & Testing Platform"
PLATFORM_VERSION = "1.0.0"


def print_identity(employee_id, name):
    print(f"{PLATFORM_NAME} v{PLATFORM_VERSION}")
    print(f"Submitted by: {name or '-'} (employee ID: {employee_id or '-'})")


def run_demo():
    """Print example results of each data processing function."""
    print("== Demo: Data Processing Module ==")
    print("compare_numbers(3, 5)            ->", utils.compare_numbers(3, 5))
    print("compare_numbers(5, 5)            ->", utils.compare_numbers(5, 5))
    print("compare_numbers(7, 5)            ->", utils.compare_numbers(7, 5))

    evens = utils.filter_data(range(10), lambda x: x % 2 == 0)
    print("filter_data(0..9, even)          ->", evens)

    add_ten = utils.create_adder(10)
    print("create_adder(10)(5)              ->", add_ten(5))

    print("extract_unique(['a','b','a','c','b']) ->",
          utils.extract_unique(["a", "b", "a", "c", "b"]))

    template = {"host": "{env}", "ports": ["{env}-1", "{env}-2"]}
    print("recursive_replace(template)      ->",
          utils.recursive_replace(template, "{env}", "prod"))

    mapping = {"red": "R", "green": "G", "blue": "B"}
    print("batch_map_replace(['red','blue'])->",
          utils.batch_map_replace(["red", "blue"], mapping))
    return 0


def run_tests():
    """Run all unit tests with verbose output. Returns a process exit code."""
    print("== Unit Tests ==")
    if not os.path.isdir(TESTS_DIR):
        print(f"No tests directory found at {TESTS_DIR}")
        return 1
    loader = unittest.TestLoader()
    suite = loader.discover(
        start_dir=TESTS_DIR, pattern="test*.py", top_level_dir=TESTS_DIR
    )
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    return 0 if result.wasSuccessful() else 1


def build_parser():
    parser = argparse.ArgumentParser(
        prog="dataplatform",
        description=PLATFORM_NAME + " command-line interface.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("demo", help="Run example calls of the data processing functions")
    sub.add_parser("test", help="Run all unit tests")

    score_parser = sub.add_parser("score", help="Run tests and produce a score report")
    scoring.add_report_arguments(score_parser)

    all_parser = sub.add_parser("all", help="Run demo, tests and score report")
    scoring.add_report_arguments(all_parser)

    for subparser in (sub.choices["demo"], sub.choices["test"],
                      score_parser, all_parser):
        scoring.add_identity_arguments(subparser)
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    command_arguments = " ".join(sys.argv[1:] if argv is None else argv)

    print_identity(args.employee_id, args.name)

    if args.command == "demo":
        return run_demo()

    if args.command == "test":
        return run_tests()

    if args.command == "score":
        report = scoring.run_scoring(
            employee_id=args.employee_id,
            name=args.name,
            command_arguments=command_arguments,
        )
        scoring.emit_report(report, args.output_format, args.output)
        return 0

    if args.command == "all":
        exit_code = run_demo()
        print()
        test_code = run_tests()
        print()
        report = scoring.run_scoring(
            employee_id=args.employee_id,
            name=args.name,
            command_arguments=command_arguments,
        )
        scoring.emit_report(report, args.output_format, args.output)
        return test_code if test_code != 0 else exit_code

    parser.error(f"unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    sys.exit(main())
