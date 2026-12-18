"""Command-line entry point for the data processing and testing platform.

Usage examples:
    python -m src.main all --employee-id E1001 --name "Alice"
    python -m src.main run
    python -m src.main test
    python -m src.main score --output reports/alice.json
    python -m src.main info

Identity options (--employee-id, --name) and --output are given before the
subcommand.
"""

from __future__ import annotations

import argparse
import sys
import unittest
from pathlib import Path
from typing import List, Optional, Sequence

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src import scoring  # noqa: E402
from src import utils  # noqa: E402

PLATFORM_NAME = "Localized Data Processing and Automated Testing Platform"
PLATFORM_VERSION = "1.0.0"
TARGET_AUDIENCE = "Data engineering and business analytics teams"


def print_info() -> int:
    """Print platform metadata and the available processing functions."""
    print(f"Platform        : {PLATFORM_NAME}")
    print(f"Version         : {PLATFORM_VERSION}")
    print(f"Target Audience : {TARGET_AUDIENCE}")
    print("Processing functions:")
    for display_name, function_name in scoring.MODULE_DEFINITIONS:
        print(f"  - {display_name} ({function_name})")
    return 0


def run_demo() -> int:
    """Execute every processing function with sample data and print results."""
    print("== Numeric Comparator ==")
    print("compare_numbers(1, 2)  =", utils.compare_numbers(1, 2))
    print("compare_numbers(2, 2)  =", utils.compare_numbers(2, 2))
    print("compare_numbers(3, 2)  =", utils.compare_numbers(3, 2))

    print("== Conditional Filter ==")
    print("filter_data([1,2,3,4], even) =", utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))

    print("== Dynamic Adder Generator ==")
    add_five = utils.create_adder(5)
    print("create_adder(5)(10) =", add_five(10))

    print("== Unique List Extractor ==")
    print("extract_unique([3,1,3,2,1]) =", utils.extract_unique([3, 1, 3, 2, 1]))

    print("== Recursive Replacer ==")
    nested = {"a": [1, {"b": 1}], "c": (1, 2)}
    print("recursive_replace(nested, 1, 0) =", utils.recursive_replace(nested, 1, 0))

    print("== Batch Mapper & Replacer ==")
    print(
        "batch_map_replace(['cat','dog','fish'], {'cat':'kitten','dog':'puppy'}) =",
        utils.batch_map_replace(["cat", "dog", "fish"], {"cat": "kitten", "dog": "puppy"}),
    )
    return 0


def run_tests() -> int:
    """Discover and run the unit tests in the tests/ directory."""
    tests_dir = scoring.TESTS_DIR
    if not tests_dir.is_dir():
        print(f"Tests directory not found: {tests_dir}", file=sys.stderr)
        return 1
    loader = unittest.TestLoader()
    suite = loader.discover(
        start_dir=str(tests_dir),
        pattern="test*.py",
        top_level_dir=str(tests_dir),
    )
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


def run_score(employee_id: Optional[str], user_name: Optional[str], output: Optional[str]) -> int:
    """Run the scoring script, print the report and optionally archive it."""
    report = scoring.evaluate(employee_id=employee_id, user_name=user_name)
    print(scoring.format_report(report))
    if output:
        path = scoring.write_report(report, Path(output))
        print(f"Report archived to: {path}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src.main",
        description=f"{PLATFORM_NAME} v{PLATFORM_VERSION}",
    )
    parser.add_argument("--employee-id", dest="employee_id", default=None, help="Employee ID of the submitter")
    parser.add_argument("--name", dest="user_name", default=None, help="Name of the submitter")
    parser.add_argument("--output", dest="output", default=None, help="Path to archive the JSON score report")
    subparsers = parser.add_subparsers(dest="command", metavar="COMMAND")
    subparsers.add_parser("info", help="Show platform information")
    subparsers.add_parser("run", help="Execute all processing functions with sample data")
    subparsers.add_parser("test", help="Run all unit tests")
    subparsers.add_parser("score", help="Run tests and print the score report")
    subparsers.add_parser("all", help="Run demo, tests and scoring (default)")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    command = args.command or "all"

    if command == "info":
        return print_info()
    if command == "run":
        return run_demo()
    if command == "test":
        return run_tests()
    if command == "score":
        return run_score(args.employee_id, args.user_name, args.output)

    # command == "all"
    codes: List[int] = []
    codes.append(print_info())
    codes.append(run_demo())
    codes.append(run_tests())
    codes.append(run_score(args.employee_id, args.user_name, args.output))
    return max(codes)


if __name__ == "__main__":
    raise SystemExit(main())
