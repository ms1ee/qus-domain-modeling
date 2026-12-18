"""Command-line interface for the data processing and testing platform.

Usage (from the project root):
    python -m src demo
    python -m src test
    python -m src score --employee-id E001 --name "Alice" [--output-dir reports]
    python -m src all   --employee-id E001 --name "Alice"
"""

import argparse
import sys
import unittest
from pathlib import Path
from typing import List, Optional

from . import PLATFORM_NAME, PLATFORM_VERSION, PLATFORM_ENVIRONMENT
from . import utils
from .scoring import DEFAULT_OUTPUT_DIR, TESTS_DIR, format_report, run_scoring, _ensure_import_paths


def run_demo() -> None:
    """Execute every data processing function on sample data and print the results."""
    print(f"{PLATFORM_NAME} v{PLATFORM_VERSION} ({PLATFORM_ENVIRONMENT})")
    print("-" * 60)
    print("compare_numbers(3, 5)            ->", utils.compare_numbers(3, 5))
    print("compare_numbers(5, 5)            ->", utils.compare_numbers(5, 5))
    print("compare_numbers(7, 5)            ->", utils.compare_numbers(7, 5))

    data = [1, 2, 3, 4, 5, 6]
    print("filter_data(even)                ->",
          utils.filter_data(data, lambda x: x % 2 == 0))

    add_ten = utils.create_adder(10)
    print("create_adder(10)(5)              ->", add_ten(5))

    print("extract_unique([a,b,a,c,b,d])    ->",
          utils.extract_unique(["a", "b", "a", "c", "b", "d"]))

    config = {"env": "{{ENV}}", "nested": ["{{ENV}}", {"k": "{{ENV}}"}]}
    print("recursive_replace(config)        ->",
          utils.recursive_replace(config, "{{ENV}}", "prod"))

    print("batch_map_replace(labels)        ->",
          utils.batch_map_replace(["red", "green", "blue"],
                                  {"red": "R", "green": "G"}))


def run_tests() -> int:
    """Run the full unit test suite in tests/ and return 0 on success, 1 otherwise."""
    _ensure_import_paths()
    if not TESTS_DIR.is_dir():
        print(f"Tests directory not found: {TESTS_DIR}")
        return 1
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=str(TESTS_DIR), pattern="test_*.py",
                            top_level_dir=str(TESTS_DIR))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


def run_score(args: argparse.Namespace) -> int:
    """Run scoring, archive the report and print it."""
    output_dir = Path(args.output_dir) if args.output_dir else DEFAULT_OUTPUT_DIR
    parameters = {"command": args.command, "outputDir": str(output_dir)}
    report = run_scoring(employee_id=args.employee_id, name=args.name,
                         output_dir=output_dir, parameters=parameters)
    print(format_report(report))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description="Localized data processing and automated testing platform.")
    parser.add_argument("--version", action="version",
                        version=f"{PLATFORM_NAME} {PLATFORM_VERSION}")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("demo", help="Run all data processing functions on sample data.")
    sub.add_parser("test", help="Run the full unit test suite.")

    for name, help_text in (
        ("score", "Run tests, compute module scores and archive the report."),
        ("all", "Run demo, then tests and scoring."),
    ):
        p = sub.add_parser(name, help=help_text)
        p.add_argument("--employee-id", dest="employee_id", default=None,
                       help="Employee ID used to identify the submission.")
        p.add_argument("--name", dest="name", default=None,
                       help="Participant name used to identify the submission.")
        p.add_argument("--output-dir", dest="output_dir", default=None,
                       help="Directory for archived score reports (default: reports/).")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "demo":
        run_demo()
        return 0
    if args.command == "test":
        return run_tests()
    if args.command == "score":
        return run_score(args)
    if args.command == "all":
        run_demo()
        print()
        status = run_tests()
        print()
        score_status = run_score(args)
        return status if status != 0 else score_status
    parser.error(f"unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    sys.exit(main())
