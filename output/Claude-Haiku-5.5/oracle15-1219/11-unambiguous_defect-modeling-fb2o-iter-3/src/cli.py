"""Command-line interface for the data processing and testing platform.

Usage (from the project root):
    python -m src.cli demo
    python -m src.cli test
    python -m src.cli score --employee-id E001 --name "Alice"
    python -m src.cli all --employee-id E001 --name "Alice"
"""

import argparse
import sys
import unittest
from typing import List, Optional

from src import scoring
from src import utils


def run_demo() -> int:
    """Print example results of every processing function."""
    print("compare_numbers(1, 2)        =", utils.compare_numbers(1, 2))
    print("compare_numbers(5, 5)        =", utils.compare_numbers(5, 5))
    print("compare_numbers(9, 3.5)      =", utils.compare_numbers(9, 3.5))
    print(
        "filter_data([1..6], even)    =",
        utils.filter_data([1, 2, 3, 4, 5, 6], lambda x: x % 2 == 0),
    )
    add_five = utils.create_adder(5)
    print("create_adder(5)(10)          =", add_five(10))
    print("extract_unique([3,1,3,2,1])  =", utils.extract_unique([3, 1, 3, 2, 1]))
    config = {"env": "{{ENV}}", "nested": ["{{ENV}}", {"deep": "{{ENV}}"}]}
    print(
        "recursive_replace(config)    =",
        utils.recursive_replace(config, "{{ENV}}", "prod"),
    )
    print(
        "batch_map_replace(labels)    =",
        utils.batch_map_replace(["red", "blue", "green"], {"red": "RED", "blue": "BLUE"}),
    )
    return 0


def run_tests() -> int:
    """Run all unit tests in the tests/ directory."""
    suite = scoring.build_suite()
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


def run_score(employee_id: Optional[str], name: Optional[str], output_dir: str) -> int:
    """Run the scoring script, print the report and save it to disk."""
    report, path = scoring.run_scoring(
        employee_id=employee_id, name=name, output_dir=output_dir
    )
    print(scoring.format_report(report))
    print(f"Report saved to: {path}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src.cli",
        description="Localized data processing and automated testing platform.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("demo", help="Show example output of all processing functions.")
    subparsers.add_parser("test", help="Run all unit tests.")

    for cmd, help_text in (
        ("score", "Run unit tests and produce a score report."),
        ("all", "Run demo, unit tests and scoring in sequence."),
    ):
        sub = subparsers.add_parser(cmd, help=help_text)
        sub.add_argument("--employee-id", dest="employee_id", default=None,
                         help="Participant employee ID.")
        sub.add_argument("--name", dest="name", default=None, help="Participant name.")
        sub.add_argument("--output-dir", dest="output_dir", default=scoring.DEFAULT_OUTPUT_DIR,
                         help="Directory where the JSON score report is written.")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "demo":
        return run_demo()
    if args.command == "test":
        return run_tests()
    if args.command == "score":
        return run_score(args.employee_id, args.name, args.output_dir)
    if args.command == "all":
        run_demo()
        print()
        test_code = run_tests()
        print()
        score_code = run_score(args.employee_id, args.name, args.output_dir)
        return 0 if test_code == 0 and score_code == 0 else 1

    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
