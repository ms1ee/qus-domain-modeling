"""Command-line entry point for the data processing and testing platform.

Usage (from the project root):
    python src/cli.py [--user-id ID] [--name NAME] [--output FILE] [COMMAND]

Commands:
    demo   Run example calls of every data processing function.
    test   Run all unit tests in the tests/ directory.
    score  Run tests per module and print pass rates and total score.
    all    Run demo, tests and scoring (default).
"""

import argparse
import datetime
import os
import sys
import unittest

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")

if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import scoring  # noqa: E402
import utils  # noqa: E402

COMMANDS = ("demo", "test", "score", "all")


def print_banner(user_id, name) -> None:
    """Print the submitter identity and the run time."""
    print("=" * 60)
    print("Data Processing & Automated Testing Platform")
    print(f"User ID : {user_id or '-'}")
    print(f"Name    : {name or '-'}")
    print(f"Time    : {datetime.datetime.now().isoformat(timespec='seconds')}")
    print("=" * 60)


def run_demo() -> None:
    """Execute every data processing function with sample inputs and print results."""
    print("[Demo] Data processing module")
    print(f"compare_numbers(3, 5)      -> {utils.compare_numbers(3, 5)}")
    print(f"compare_numbers(5, 5)      -> {utils.compare_numbers(5, 5)}")
    print(f"compare_numbers(7, 2)      -> {utils.compare_numbers(7, 2)}")
    print(f"filter_data([1,-2,3,-4], x>0) -> "
          f"{utils.filter_data([1, -2, 3, -4], lambda x: x > 0)}")
    adder = utils.create_adder(5)
    print(f"create_adder(5)(10)        -> {adder(10)}")
    print(f"extract_unique([1,2,1,3,2]) -> {utils.extract_unique([1, 2, 1, 3, 2])}")
    nested = {"a": [1, "x", {"b": "x"}], "c": ("x", 2)}
    print(f"recursive_replace(nested, 'x', 'y') -> "
          f"{utils.recursive_replace(nested, 'x', 'y')}")
    print(f"batch_map_replace(['a','b','c'], {{'a':'A','b':'B'}}) -> "
          f"{utils.batch_map_replace(['a', 'b', 'c'], {'a': 'A', 'b': 'B'})}")


def run_tests() -> bool:
    """Run all unit tests in tests/ with verbose output. Returns True on success."""
    if not os.path.isdir(TESTS_DIR):
        print(f"Tests directory not found: {TESTS_DIR}")
        return False
    suite = unittest.TestLoader().discover(
        start_dir=TESTS_DIR, pattern="test_*.py", top_level_dir=TESTS_DIR
    )
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return result.wasSuccessful()


def run_score(user_id, name, output):
    """Compute and print the score report; optionally save it as JSON."""
    report = scoring.compute_report(TESTS_DIR, user_id=user_id, name=name)
    print(scoring.format_report(report))
    if output:
        scoring.save_report(report, output)
        print(f"Report saved to: {output}")
    return report


def build_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="dataplatform",
        description="Localized data processing and automated testing platform.",
    )
    parser.add_argument("--user-id", "--id", dest="user_id", default=None,
                        help="submitter identity, e.g. employee ID")
    parser.add_argument("--name", default=None, help="submitter name")
    parser.add_argument("--output", default=None,
                        help="path of the JSON score report to save (score/all)")
    parser.add_argument("command", nargs="?", default="all", choices=COMMANDS,
                        help="command to run (default: all)")
    return parser


def main(argv=None) -> int:
    """Entry point. Returns the process exit code."""
    args = build_parser().parse_args(argv)
    print_banner(args.user_id, args.name)

    exit_code = 0
    if args.command in ("demo", "all"):
        run_demo()
        print()

    if args.command in ("test", "all"):
        print("[Test] Running unit tests")
        if not run_tests():
            exit_code = 1
        print()

    if args.command in ("score", "all"):
        report = run_score(args.user_id, args.name, args.output)
        if report["total_score"] < 100:
            exit_code = exit_code or 0  # scoring reports quality; it does not fail the run

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
