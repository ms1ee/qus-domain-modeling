"""Command-line entry point.

Usage:
    python -m src.cli [--employee-id ID] [--name NAME] [command]

Commands:
    all    (default) run the demo, the unit tests and the local scoring
    demo   run every data processing function with sample data
    test   run all unit tests
    score  run local scoring and archive the report
"""

from __future__ import annotations

import argparse
import sys
from typing import List, Optional

from .scoring import (
    REPORTS_DIR,
    TESTS_DIR,
    build_score_report,
    format_report,
    run_unit_tests,
    save_report,
)

from utils import (  # noqa: E402  (SRC_DIR is put on sys.path by scoring)
    batch_map_replace,
    compare_numbers,
    create_adder,
    extract_unique,
    filter_data,
    recursive_replace,
)

COMMANDS = ("all", "demo", "test", "score")


def run_demo() -> None:
    """Print the output of every data processing function using sample data."""
    print("== Data Processing Demo ==")
    print("compare_numbers(3, 5)            =", compare_numbers(3, 5))
    print("compare_numbers(5, 5)            =", compare_numbers(5, 5))
    print("compare_numbers(7, 2)            =", compare_numbers(7, 2))
    print("filter_data([1..6], even)        =",
          filter_data([1, 2, 3, 4, 5, 6], lambda x: x % 2 == 0))
    add_five = create_adder(5)
    print("create_adder(5)(10)              =", add_five(10))
    print("extract_unique([3,1,3,2,1])      =", extract_unique([3, 1, 3, 2, 1]))
    nested = {"a": [1, {"b": 1}], "c": (1, 2)}
    print("recursive_replace(nested, 1, 0)  =", recursive_replace(nested, 1, 0))
    print("batch_map_replace(list, mapping) =",
          batch_map_replace(["red", "blue", "green"], {"red": "R", "blue": "B"}))


def _identity(args: argparse.Namespace):
    employee_id = getattr(args, "employee_id", None) or ""
    name = getattr(args, "name", None) or ""
    return employee_id, name


def cmd_test() -> int:
    print("== Unit Tests ==")
    ok = run_unit_tests(TESTS_DIR)
    print("RESULT:", "PASSED" if ok else "FAILED")
    return 0 if ok else 1


def cmd_score(employee_id: str, name: str, argv: List[str]) -> int:
    report = build_score_report(employee_id=employee_id, user_name=name, tests_dir=TESTS_DIR)
    print(format_report(report))
    path = save_report(report, argv, REPORTS_DIR)
    print(f"Report archived to: {path}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src.cli",
        description="Data processing platform: demo, unit tests and local scoring.",
    )
    parser.add_argument("--employee-id", dest="employee_id", default=None,
                        help="Employee ID of the submitter")
    parser.add_argument("--name", dest="name", default=None,
                        help="Name of the submitter")

    subparsers = parser.add_subparsers(dest="command", metavar="command")
    for command in COMMANDS:
        sub = subparsers.add_parser(command, help=f"run '{command}'")
        # SUPPRESS keeps identity values given before the subcommand intact.
        sub.add_argument("--employee-id", dest="employee_id", default=argparse.SUPPRESS,
                         help="Employee ID of the submitter")
        sub.add_argument("--name", dest="name", default=argparse.SUPPRESS,
                         help="Name of the submitter")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    parser = build_parser()
    args = parser.parse_args(raw_argv)
    command = args.command or "all"
    employee_id, name = _identity(args)

    if command == "demo":
        run_demo()
        return 0
    if command == "test":
        return cmd_test()
    if command == "score":
        return cmd_score(employee_id, name, raw_argv)

    # command == "all": one-click execution of demo, tests and scoring.
    run_demo()
    print()
    test_code = cmd_test()
    print()
    score_code = cmd_score(employee_id, name, raw_argv)
    return test_code if test_code != 0 else score_code


if __name__ == "__main__":
    sys.exit(main())
