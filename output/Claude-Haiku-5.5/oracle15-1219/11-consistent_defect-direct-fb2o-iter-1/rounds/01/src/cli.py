"""Command-line interface.

Usage (from the project root):
    python -m src demo  [--user-id ID] [--name NAME]
    python -m src test  [--user-id ID] [--name NAME] [-v]
    python -m src score [--user-id ID] [--name NAME]
    python -m src all   [--user-id ID] [--name NAME]
"""

import argparse
import sys

from . import scoring
from . import utils


def build_parser():
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description="Localized data processing and automated testing platform.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    identity = argparse.ArgumentParser(add_help=False)
    identity.add_argument(
        "--user-id", default="anonymous",
        help="Employee ID or other identifier used to archive the result.",
    )
    identity.add_argument(
        "--name", default="anonymous",
        help="Name of the submitter used to archive the result.",
    )

    subparsers.add_parser(
        "demo", parents=[identity], help="Run example calls of all utility functions."
    )

    test_parser = subparsers.add_parser(
        "test", parents=[identity], help="Run all automated unit tests."
    )
    test_parser.add_argument("-v", "--verbose", action="store_true", help="Verbose output.")

    subparsers.add_parser(
        "score", parents=[identity],
        help="Run tests, print per-module pass rates and total score, save a report.",
    )

    subparsers.add_parser(
        "all", parents=[identity],
        help="Run demo, tests and scoring in one command.",
    )
    return parser


def run_demo(out=print):
    out("compare_numbers(1, 2)            ->", utils.compare_numbers(1, 2))
    out("compare_numbers(5, 5)            ->", utils.compare_numbers(5, 5))
    out("compare_numbers(3.5, 1)          ->", utils.compare_numbers(3.5, 1))
    out("filter_data([1,2,3,4], even)     ->",
        utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))
    add_five = utils.create_adder(5)
    out("create_adder(5)(10)              ->", add_five(10))
    out("extract_unique([1,2,2,3,1,4])    ->", utils.extract_unique([1, 2, 2, 3, 1, 4]))
    out("recursive_replace(nested, 'x', 'y') ->",
        utils.recursive_replace({"a": ["x", {"b": "x"}], "c": "z"}, "x", "y"))
    out("batch_map_replace(['cat','dog'], map) ->",
        utils.batch_map_replace(["cat", "dog", "bird"], {"cat": "kitty", "dog": "puppy"}))


def _print_identity(args, out=print):
    out(f"Submitter: {args.name} (ID: {args.user_id})")


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "demo":
        _print_identity(args)
        run_demo()
        return 0

    if args.command == "test":
        _print_identity(args)
        _, result = scoring.run_tests(verbosity=2 if args.verbose else 1)
        return 0 if result.wasSuccessful() else 1

    if args.command == "score":
        _print_identity(args)
        report, path, _ = scoring.run_scoring(
            user_id=args.user_id, name=args.name, verbosity=1
        )
        print()
        print(scoring.format_summary(report))
        print(f"Report saved to: {path}")
        return 0

    if args.command == "all":
        _print_identity(args)
        print("\n--- Demo ---")
        run_demo()
        print("\n--- Tests and Scoring ---")
        report, path, result = scoring.run_scoring(
            user_id=args.user_id, name=args.name, verbosity=1
        )
        print()
        print(scoring.format_summary(report))
        print(f"Report saved to: {path}")
        return 0 if result.wasSuccessful() else 1

    parser.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
