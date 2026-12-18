"""Command-line entry point of the data processing and testing platform.

Examples:
    python src/main.py
    python src/main.py --employee-id E1001 --name "Alice" --mode score
    python src/main.py --mode test
    python src/main.py --mode demo
"""

import argparse
import os
import sys
import unittest
from typing import List, Optional

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import scoring  # noqa: E402
import utils  # noqa: E402

PLATFORM_NAME = "LocalDataPlatform"
PLATFORM_VERSION = "1.0.0"
MODES = ("all", "test", "score", "demo")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="main.py",
        description=f"{PLATFORM_NAME} v{PLATFORM_VERSION}: data processing and automated testing.",
    )
    parser.add_argument(
        "--mode",
        choices=MODES,
        default="all",
        help="all: demo + tests + score (default); test: unit tests only; "
             "score: tests and scoring report; demo: show function examples.",
    )
    parser.add_argument("--employee-id", default="UNKNOWN", help="Submitter employee ID.")
    parser.add_argument("--name", default="UNKNOWN", help="Submitter name.")
    parser.add_argument(
        "--output-dir",
        default=scoring.DEFAULT_OUTPUT_DIR,
        help="Directory where JSON score reports are archived.",
    )
    parser.add_argument(
        "--version", action="version", version=f"{PLATFORM_NAME} {PLATFORM_VERSION}"
    )
    return parser


def run_demo() -> None:
    """Print examples of every data processing function."""
    print("Data processing demo")
    print("-" * 40)
    print("compare_numbers(3, 5)       ->", utils.compare_numbers(3, 5))
    print("compare_numbers(5, 5)       ->", utils.compare_numbers(5, 5))
    print("compare_numbers(7, 5)       ->", utils.compare_numbers(7, 5))
    print("filter_data([1..6], even)   ->",
          utils.filter_data(range(1, 7), lambda x: x % 2 == 0))
    add10 = utils.create_adder(10)
    print("create_adder(10)(5)         ->", add10(5))
    print("extract_unique([3,1,3,2,1]) ->", utils.extract_unique([3, 1, 3, 2, 1]))
    nested = {"a": [1, {"b": 1}], "c": 2}
    print("recursive_replace(nested,1,'X') ->", utils.recursive_replace(nested, 1, "X"))
    print("batch_map_replace(['a','b'],{'a':'x','b':'y'}) ->",
          utils.batch_map_replace(["a", "b"], {"a": "x", "b": "y"}))


def run_unit_tests() -> bool:
    """Discover and run all unit tests in tests/ with verbose output."""
    if not os.path.isdir(scoring.TESTS_DIR):
        print(f"Tests directory not found: {scoring.TESTS_DIR}")
        return False
    scoring.ensure_import_path()
    suite = unittest.TestLoader().discover(
        start_dir=scoring.TESTS_DIR, top_level_dir=scoring.TESTS_DIR
    )
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return result.wasSuccessful()


def run_score(employee_id: str, name: str, output_dir: str) -> bool:
    """Run scoring, print the report, archive it, and return True if all tests passed."""
    run = scoring.run_scoring(employee_id=employee_id, name=name)
    print(scoring.format_report(run))
    path = scoring.save_report(run, output_dir)
    print(f"Report archived to: {path}")
    return all(m.failed == 0 and m.total > 0 for m in run.modules)


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    print(f"{PLATFORM_NAME} v{PLATFORM_VERSION}")
    print(f"Submitter: {args.name} ({args.employee_id})")
    print()

    if args.mode == "demo":
        run_demo()
        return 0

    if args.mode == "test":
        return 0 if run_unit_tests() else 1

    if args.mode == "score":
        return 0 if run_score(args.employee_id, args.name, args.output_dir) else 1

    # mode == "all"
    run_demo()
    print()
    tests_ok = run_unit_tests()
    print()
    score_ok = run_score(args.employee_id, args.name, args.output_dir)
    return 0 if (tests_ok and score_ok) else 1


if __name__ == "__main__":
    sys.exit(main())
