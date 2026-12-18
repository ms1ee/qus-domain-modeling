"""Command-line interface for the data processing and testing platform."""

import argparse
import os
import sys
import unittest

from src import scoring
from src import utils


def run_demo(identity=None, out=None):
    """Execute every utility function on sample data and print the results."""
    out = out or sys.stdout
    results = [
        ("compare_numbers(3, 7)", utils.compare_numbers(3, 7)),
        ("compare_numbers(7, 7.0)", utils.compare_numbers(7, 7.0)),
        ("compare_numbers(9, 2)", utils.compare_numbers(9, 2)),
        (
            "filter_data([1..10], even)",
            utils.filter_data(range(1, 11), lambda x: x % 2 == 0),
        ),
        ("create_adder(5)(10)", utils.create_adder(5)(10)),
        (
            "extract_unique(['a','b','a','c','b','d'])",
            utils.extract_unique(["a", "b", "a", "c", "b", "d"]),
        ),
        (
            "recursive_replace(nested, 'old', 'new')",
            utils.recursive_replace(
                {"k": ["old", {"x": "old"}], "y": "keep"}, "old", "new"
            ),
        ),
        (
            "batch_map_replace(['cat','dog','fish'], map)",
            utils.batch_map_replace(
                ["cat", "dog", "fish"], {"cat": "feline", "dog": "canine"}
            ),
        ),
    ]
    if identity and (identity.get("user_id") or identity.get("name")):
        print(
            f"User: {identity.get('name') or '-'} (ID: {identity.get('user_id') or '-'})",
            file=out,
        )
    print("Demo execution results:", file=out)
    for label, value in results:
        print(f"  {label} -> {value!r}", file=out)
    return True


def run_tests(out=None):
    """Run all unit tests in the tests/ directory with verbose output."""
    out = out or sys.stdout
    tests_dir = scoring.TESTS_DIR
    if not os.path.isdir(tests_dir):
        print(f"Tests directory not found: {tests_dir}", file=out)
        return False
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=tests_dir, top_level_dir=tests_dir)
    result = unittest.TextTestRunner(stream=out, verbosity=2).run(suite)
    return result.wasSuccessful()


def _identity(args):
    return {"user_id": args.user_id, "name": args.name}


def build_parser():
    """Build the argument parser with its subcommands."""
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--user-id", default=None, help="Employee ID or user identifier")
    common.add_argument("--name", default=None, help="Participant name")

    parser = argparse.ArgumentParser(
        prog="python -m src",
        description="Data processing and automated testing platform.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("run", parents=[common], help="Execute all functions with sample data")
    sub.add_parser("test", parents=[common], help="Run all unit tests")

    p_score = sub.add_parser("score", parents=[common], help="Compute local score report")
    p_score.add_argument("--archive-dir", default=None, help="Directory to archive JSON reports")

    p_all = sub.add_parser("all", parents=[common], help="Run demo, tests and scoring")
    p_all.add_argument("--archive-dir", default=None, help="Directory to archive JSON reports")
    return parser


def main(argv=None):
    """CLI entry point. Returns a process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)
    identity = _identity(args)
    out = sys.stdout

    if args.command == "run":
        run_demo(identity, out)
        return 0

    if args.command == "test":
        return 0 if run_tests(out) else 1

    if args.command == "score":
        scoring.run_scoring(identity, archive_dir=args.archive_dir, out=out)
        return 0

    if args.command == "all":
        run_demo(identity, out)
        print("", file=out)
        ok = run_tests(out)
        print("", file=out)
        scoring.run_scoring(identity, archive_dir=args.archive_dir, out=out)
        return 0 if ok else 1

    parser.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
