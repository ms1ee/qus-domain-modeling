"""Command-line interface for the data processing and testing platform.

Examples:
    python -m src                              # demo + tests + score
    python -m src --user-id E001 --name Alice  # with identity marking
    python -m src test
    python -m src score --output reports/out.json
"""

import argparse
import sys
import time
import unittest

from src import scoring
from src import utils

ANONYMOUS = "anonymous"


def _identity(args):
    return {
        "user_id": args.user_id or ANONYMOUS,
        "name": args.name or ANONYMOUS,
    }


def _print_banner(identity):
    print("=" * 64)
    print("Data Processing Platform")
    print("User ID : {}".format(identity["user_id"]))
    print("Name    : {}".format(identity["name"]))
    print("Started : {}".format(time.strftime("%Y-%m-%d %H:%M:%S")))
    print("=" * 64)


def cmd_demo(identity):
    """Show example usages of every utility function."""
    _print_banner(identity)
    print("[compare_numbers]")
    print("  compare_numbers(3, 5)  =", utils.compare_numbers(3, 5))
    print("  compare_numbers(5, 5)  =", utils.compare_numbers(5, 5))
    print("  compare_numbers(7, 5)  =", utils.compare_numbers(7, 5))

    print("[filter_data]")
    print("  filter_data([1, -2, 3, -4], lambda x: x > 0) =",
          utils.filter_data([1, -2, 3, -4], lambda x: x > 0))

    print("[create_adder]")
    add10 = utils.create_adder(10)
    print("  create_adder(10)(5) =", add10(5))

    print("[extract_unique]")
    print("  extract_unique([3, 1, 3, 2, 1]) =", utils.extract_unique([3, 1, 3, 2, 1]))

    print("[recursive_replace]")
    nested = {"a": [1, "x", {"b": "x"}], "c": "x"}
    print("  recursive_replace(nested, 'x', 'y') =",
          utils.recursive_replace(nested, "x", "y"))

    print("[batch_map_replace]")
    print("  batch_map_replace(['cat', 'dog', 'cow'], {'cat': 'kitty', 'dog': 'puppy'}) =",
          utils.batch_map_replace(["cat", "dog", "cow"], {"cat": "kitty", "dog": "puppy"}))
    print()
    return 0


def cmd_test(identity):
    """Run all unit tests with verbose output."""
    _print_banner(identity)
    suite = scoring.discover_suite()
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    print()
    return 0 if result.wasSuccessful() else 1


def cmd_score(identity, output=None, archive=True):
    """Run tests, print per-module and total scores, and archive the report."""
    _print_banner(identity)
    report, path = scoring.run_score(identity, output=output, archive=archive)
    print(scoring.format_report(report))
    if path:
        print("Report saved to: {}".format(path))
    summary = report["summary"]
    return 0 if summary["total"] > 0 and summary["failed"] == 0 else 1


def build_parser():
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description="Local data processing and automated testing platform.",
    )
    parser.add_argument("--user-id", dest="user_id", default=None,
                        help="employee ID or other user identifier")
    parser.add_argument("--name", dest="name", default=None,
                        help="user name for identity marking")

    subparsers = parser.add_subparsers(dest="command", metavar="COMMAND")
    subparsers.add_parser("demo", help="show examples of all utility functions")
    subparsers.add_parser("test", help="run all unit tests")

    score_parser = subparsers.add_parser("score", help="run tests and compute scores")
    _add_score_arguments(score_parser)

    all_parser = subparsers.add_parser("all", help="demo, tests and score (default)")
    _add_score_arguments(all_parser)
    return parser


def _add_score_arguments(parser):
    parser.add_argument("--output", "-o", default=None,
                        help="path of the JSON score report to write")
    parser.add_argument("--no-archive", action="store_true",
                        help="do not archive the score report to reports/")


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    identity = _identity(args)
    command = args.command or "all"
    output = getattr(args, "output", None)
    archive = not getattr(args, "no_archive", False)

    try:
        if command == "demo":
            return cmd_demo(identity)
        if command == "test":
            return cmd_test(identity)
        if command == "score":
            return cmd_score(identity, output=output, archive=archive)
        # "all": one-click execution of demo, tests and score
        codes = [cmd_demo(identity), cmd_test(identity), cmd_score(identity, output, archive)]
        return 0 if all(code == 0 for code in codes) else 1
    except FileNotFoundError as exc:
        print("Error: {}".format(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
