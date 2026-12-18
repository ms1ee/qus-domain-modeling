"""Command-line interface for the platform.

Examples:
    python -m src --employee-id E001 --name "Alice" --mode all
    python -m src --mode test
    python -m src --mode score --output reports/score.json
    python -m src --mode demo
"""

import argparse
import datetime
import sys
import unittest

from src import PLATFORM_NAME, PLATFORM_VERSION
from src import scoring
from src import utils

MODES = ("all", "test", "score", "demo")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description=f"{PLATFORM_NAME}: run data processing functions, tests and scoring.",
    )
    parser.add_argument("--employee-id", default="anonymous",
                        help="employee ID used to identify the submission")
    parser.add_argument("--name", default="anonymous",
                        help="user name used to identify the submission")
    parser.add_argument("--mode", choices=MODES, default="all",
                        help="all: demo+tests+score (default); test; score; demo")
    parser.add_argument("--output", default=None,
                        help="optional path to write the JSON score report")
    parser.add_argument("--version", action="version",
                        version=f"{PLATFORM_NAME} {PLATFORM_VERSION}")
    return parser


def run_demo() -> None:
    """Print examples of every data processing function."""
    print("-- compare_numbers --")
    print(utils.compare_numbers(1, 2), utils.compare_numbers(2, 2), utils.compare_numbers(3, 2))
    print("-- filter_data --")
    print(utils.filter_data([1, -2, 3, -4], lambda x: x > 0))
    print("-- create_adder --")
    add5 = utils.create_adder(5)
    print(add5(10))
    print("-- extract_unique --")
    print(utils.extract_unique(["a", "b", "a", "c", "b"]))
    print("-- recursive_replace --")
    print(utils.recursive_replace({"k": ["x", {"n": "x"}], "m": "y"}, "x", "z"))
    print("-- batch_map_replace --")
    print(utils.batch_map_replace(["US", ["CN", "FR"]], {"US": "United States", "CN": "China"}))


def run_tests() -> bool:
    """Discover and run all tests under tests/. Returns True if all pass."""
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=scoring.TESTS_DIR, top_level_dir=scoring.TESTS_DIR)
    if suite.countTestCases() == 0:
        print("No tests found in", scoring.TESTS_DIR)
        return False
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return result.wasSuccessful()


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    submitted_at = datetime.datetime.now().isoformat(timespec="seconds")
    print(f"{PLATFORM_NAME} v{PLATFORM_VERSION}")
    print(f"Employee ID: {args.employee_id} | Name: {args.name} | "
          f"Mode: {args.mode} | Submitted At: {submitted_at}")

    exit_code = 0
    if args.mode in ("demo", "all"):
        run_demo()
    if args.mode in ("test", "all"):
        ok = run_tests()
        if not ok:
            exit_code = 1
    if args.mode in ("score", "all"):
        report = scoring.evaluate(employee_id=args.employee_id, name=args.name)
        print(scoring.format_report(report))
        if args.output:
            path = scoring.write_report(report, args.output)
            print(f"Score report written to {path}")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
