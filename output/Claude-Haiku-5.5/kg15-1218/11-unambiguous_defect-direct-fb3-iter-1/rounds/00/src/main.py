"""Command-line entry point.

Examples:
    python -m src.main --demo
    python -m src.main --test --user-id E1001 --name Alice
    python -m src.main --all --user-id E1001 --name Alice --report-dir reports
"""

import argparse
import os
import sys

from src import utils
from src import scoring


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src.main",
        description="Data processing toolkit with automated tests and local scoring.",
    )
    parser.add_argument("--demo", action="store_true",
                        help="Run a demonstration of all data processing functions.")
    parser.add_argument("--test", action="store_true",
                        help="Run the unit tests in tests/ and print the score report.")
    parser.add_argument("--all", action="store_true",
                        help="Run the demonstration and the tests/score report.")
    parser.add_argument("--user-id", dest="user_id", default=None,
                        help="Employee ID or other user identifier for result archiving.")
    parser.add_argument("--name", default=None, help="User name for result archiving.")
    parser.add_argument("--report-dir", dest="report_dir", default=None,
                        help="Directory where the JSON score report is archived.")
    return parser


def run_demo() -> None:
    print("== compare_numbers ==")
    print(utils.compare_numbers(3, 5), utils.compare_numbers(5, 5), utils.compare_numbers(7, 5))

    print("== filter_data ==")
    print(utils.filter_data([1, -2, 3, -4, 5], lambda x: x > 0))

    print("== create_adder ==")
    add10 = utils.create_adder(10)
    print(add10(5))

    print("== extract_unique ==")
    print(utils.extract_unique(["a", "b", "a", "c", "b"]))

    print("== recursive_replace ==")
    config = {"host": "${HOST}", "ports": ["${PORT}", 80], "nested": {"x": "${HOST}"}}
    print(utils.recursive_replace(config, "${HOST}", "localhost"))

    print("== batch_map_replace ==")
    labels = {"status": "A", "level": "B"}
    print(utils.batch_map_replace(labels, {"A": "Active", "B": "Basic"}))
    print(utils.batch_map_replace(["A", "C"], {"A": "Active"}))


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if not (args.demo or args.test or args.all):
        parser.print_help()
        return 0

    if args.demo or args.all:
        run_demo()

    exit_code = 0
    if args.test or args.all:
        report_dir = args.report_dir
        if report_dir and not os.path.isabs(report_dir):
            report_dir = os.path.join(os.getcwd(), report_dir)
        exit_code = scoring.main(user_id=args.user_id, name=args.name, report_dir=report_dir)
    elif args.user_id or args.name:
        print(f"User ID: {args.user_id or '-'}  Name: {args.name or '-'}")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
