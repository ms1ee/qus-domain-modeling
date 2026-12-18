"""Command-line interface for the platform.

Usage:
    python -m src [command] [--employee-id ID] [--name NAME]
                  [--format text|json] [--output PATH]

Commands:
    run    (default) run the demo, then the tests and the local score report
    demo   run example calls of every data processing function
    test   run the unit tests with verbose output
    score  run the unit tests and print the score report
"""

from __future__ import annotations

import argparse
import sys
import unittest
from typing import List, Optional

from . import PLATFORM_NAME, __version__
from . import utils
from .scoring import (
    FORMATS,
    UserIdentity,
    all_passed,
    build_report,
    discover_suite,
    format_report,
    write_report,
)

COMMANDS = ("run", "demo", "test", "score")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description=f"{PLATFORM_NAME}: data processing functions, unit tests and local scoring.",
    )
    parser.add_argument(
        "command",
        nargs="?",
        default="run",
        choices=COMMANDS,
        help="command to execute (default: run)",
    )
    parser.add_argument("--employee-id", default="", help="employee ID of the submitter")
    parser.add_argument("--name", default="", help="name of the submitter")
    parser.add_argument(
        "--format", choices=FORMATS, default="text", help="score report format (default: text)"
    )
    parser.add_argument("--output", default=None, help="also write the score report to this file")
    parser.add_argument(
        "--version", action="version", version=f"{PLATFORM_NAME} {__version__}"
    )
    return parser


def run_demo() -> None:
    """Print example calls of every data processing function."""
    print("=== Data Processing Demo ===")
    print("compare_numbers(3, 5)          ->", utils.compare_numbers(3, 5))
    print("compare_numbers(5, 5)          ->", utils.compare_numbers(5, 5))
    print("compare_numbers(7, 5)          ->", utils.compare_numbers(7, 5))
    print("filter_data([1..10], x > 5)    ->", utils.filter_data(range(1, 11), lambda x: x > 5))
    add_five = utils.create_adder(5)
    print("create_adder(5)(10)            ->", add_five(10))
    print("extract_unique([3,1,3,2,1])    ->", utils.extract_unique([3, 1, 3, 2, 1]))
    template = {"host": "{env}", "paths": ["{env}/a", {"deep": "{env}"}]}
    print(
        "recursive_replace(template)    ->",
        utils.recursive_replace(template, "{env}", "prod"),
    )
    print(
        "batch_map_replace(['a','b'])   ->",
        utils.batch_map_replace(["a", "b", "c"], {"a": "alpha", "b": "beta"}),
    )


def run_tests_verbose() -> int:
    """Run the unit tests with verbose output. Returns the process exit code."""
    suite = discover_suite()
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


def _score(identity: UserIdentity, args: argparse.Namespace) -> int:
    report = build_report(identity, output_format=args.format)
    print(format_report(report))
    if args.output:
        write_report(report, args.output)
        print(f"\nReport written to {args.output}")
    return 0 if all_passed(report) else 1


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    identity = UserIdentity(employee_id=args.employee_id, name=args.name)

    if args.command == "demo":
        run_demo()
        return 0
    if args.command == "test":
        return run_tests_verbose()
    if args.command == "score":
        return _score(identity, args)

    # command == "run"
    run_demo()
    print()
    return _score(identity, args)


if __name__ == "__main__":
    sys.exit(main())
