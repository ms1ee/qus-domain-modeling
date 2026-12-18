"""Command-line interface of the platform."""

import argparse
import sys
import unittest

from src.models import UserIdentity
from src.platform_info import PLATFORM_NAME, VERSION
from src.scoring import DEFAULT_REPORT_PATH, build_report, discover_tests, format_report, write_report
from src.utils import (
    batch_map_replace,
    compare_numbers,
    create_adder,
    extract_unique,
    filter_data,
    recursive_replace,
)


def run_demo():
    """Print a demonstration of every data processing function."""
    print("== Numeric Comparator ==")
    print("compare_numbers(3, 5) =", compare_numbers(3, 5))
    print("compare_numbers(5, 5) =", compare_numbers(5, 5))
    print("compare_numbers(7, 5) =", compare_numbers(7, 5))

    print("\n== Conditional Filter ==")
    print("filter_data([1, 2, 3, 4], lambda x: x % 2 == 0) =",
          filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))

    print("\n== Dynamic Adder Generator ==")
    add_ten = create_adder(10)
    print("create_adder(10)(5) =", add_ten(5))

    print("\n== Unique List Extractor ==")
    print("extract_unique(['a', 'b', 'a', 'c']) =", extract_unique(["a", "b", "a", "c"]))

    print("\n== Recursive Replacer ==")
    template = {"host": "${HOST}", "ports": ["${HOST}", 80], "nested": {"name": "${HOST}"}}
    print("recursive_replace(...) =", recursive_replace(template, "${HOST}", "localhost"))

    print("\n== Batch Mapper & Replacer ==")
    labels = {"A": "Alpha", ("B", "C"): "BeeOrCee"}
    print("batch_map_replace(['A', 'B', 'C', 'D'], ...) =",
          batch_map_replace(["A", "B", "C", "D"], labels))
    return 0


def _identity(args):
    return UserIdentity(
        employee_id=args.employee_id if args.employee_id else "anonymous",
        name=args.name if args.name else "anonymous",
    )


def cmd_demo(args):
    run_demo()
    return 0


def cmd_test(args):
    suite = discover_tests()
    runner = unittest.TextTestRunner(verbosity=2, stream=sys.stdout)
    result = runner.run(suite)
    return 0 if result.wasSuccessful() else 1


def cmd_score(args):
    report = build_report(identity=_identity(args))
    path = write_report(report, args.output)
    print(format_report(report))
    print(f"\nReport written to: {path}")
    return 0


def cmd_all(args):
    run_demo()
    print()
    report = build_report(identity=_identity(args))
    path = write_report(report, args.output)
    print(format_report(report))
    print(f"\nReport written to: {path}")
    return 0


COMMANDS = {
    "demo": cmd_demo,
    "test": cmd_test,
    "score": cmd_score,
    "all": cmd_all,
}


def build_parser():
    identity_parent = argparse.ArgumentParser(add_help=False)
    identity_parent.add_argument("--employee-id", dest="employee_id", default=None,
                                 help="employee ID of the submitting user")
    identity_parent.add_argument("--name", dest="name", default=None,
                                 help="name of the submitting user")

    # Subcommand copies must not overwrite values given before the subcommand.
    sub_identity = argparse.ArgumentParser(add_help=False)
    sub_identity.add_argument("--employee-id", dest="employee_id", default=argparse.SUPPRESS)
    sub_identity.add_argument("--name", dest="name", default=argparse.SUPPRESS)

    parser = argparse.ArgumentParser(
        prog="python -m src",
        description=f"{PLATFORM_NAME} v{VERSION}",
        parents=[identity_parent],
    )
    parser.add_argument("--version", action="version", version=f"{PLATFORM_NAME} {VERSION}")

    subparsers = parser.add_subparsers(dest="command", metavar="COMMAND")
    subparsers.add_parser("demo", parents=[sub_identity],
                          help="show demonstrations of the data processing functions")
    subparsers.add_parser("test", parents=[sub_identity],
                          help="run the unit tests with verbose output")

    score_parser = subparsers.add_parser("score", parents=[sub_identity],
                                         help="run tests and write the score report")
    score_parser.add_argument("--output", default=DEFAULT_REPORT_PATH,
                              help="path of the JSON score report")

    all_parser = subparsers.add_parser("all", parents=[sub_identity],
                                       help="run demo and scoring (default command)")
    all_parser.add_argument("--output", default=DEFAULT_REPORT_PATH,
                            help="path of the JSON score report")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    command = args.command or "all"
    if not hasattr(args, "output"):
        args.output = DEFAULT_REPORT_PATH
    return COMMANDS[command](args)


if __name__ == "__main__":
    sys.exit(main())
