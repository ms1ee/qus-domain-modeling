"""Command-line interface for the data processing platform.

Usage examples:
    python -m src.cli run --employee-id E001 --name "Alice"
    python -m src.cli test
    python -m src.cli score --format json --employee-id E001
    python -m src.cli demo
"""

from __future__ import annotations

import argparse
import sys
import unittest
from typing import List, Optional

from src import EXECUTION_ENVIRONMENT, PLATFORM_NAME, PLATFORM_VERSION
from src import scoring
from src.utils import (
    batch_map_replace,
    compare_numbers,
    create_adder,
    extract_unique,
    filter_data,
    recursive_replace,
)


def run_all_tests() -> unittest.TestResult:
    """Discover and run every test file in the tests/ directory."""
    loader = unittest.TestLoader()
    if scoring.TESTS_DIR.is_dir():
        suite = loader.discover(start_dir=str(scoring.TESTS_DIR), pattern="test_*.py")
    else:
        suite = unittest.TestSuite()
    runner = unittest.TextTestRunner(verbosity=2)
    return runner.run(suite)


def cmd_test(_args: argparse.Namespace) -> int:
    result = run_all_tests()
    return 0 if result.wasSuccessful() else 1


def cmd_score(args: argparse.Namespace) -> int:
    forwarded: List[str] = ["--format", args.format, "--output-dir", args.output_dir]
    if args.employee_id:
        forwarded += ["--employee-id", args.employee_id]
    if args.name:
        forwarded += ["--name", args.name]
    if args.no_write:
        forwarded.append("--no-write")
    return scoring.main(forwarded)


def cmd_run(args: argparse.Namespace) -> int:
    print(f"== {PLATFORM_NAME} v{PLATFORM_VERSION} ==")
    print(f"Environment: {EXECUTION_ENVIRONMENT}\n")
    print("[1/2] Running unit tests")
    result = run_all_tests()
    print("\n[2/2] Scoring")
    score_code = cmd_score(args)
    tests_ok = result.wasSuccessful()
    if not tests_ok:
        print("\nSome tests failed.")
    return 0 if tests_ok and score_code == 0 else 1


def cmd_demo(_args: argparse.Namespace) -> int:
    print("compare_numbers(3, 5)        ->", compare_numbers(3, 5))
    print("compare_numbers(5, 5)        ->", compare_numbers(5, 5))
    print("compare_numbers(7, 5)        ->", compare_numbers(7, 5))
    print("filter_data([1..10], even)   ->", filter_data(range(1, 11), lambda x: x % 2 == 0))
    add5 = create_adder(5)
    print("create_adder(5)(10)          ->", add5(10))
    print("extract_unique([3,1,3,2,1])  ->", extract_unique([3, 1, 3, 2, 1]))
    template = {"host": "{{env}}", "ports": ["{{env}}", 8080], "nested": {"k": "{{env}}"}}
    print("recursive_replace(template)  ->",
          recursive_replace(template, "{{env}}", "prod"))
    print("batch_map_replace(labels)    ->",
          batch_map_replace(["red", "blue", "green"], {"red": "R", "blue": "B"}))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src.cli",
        description="Local data processing and automated testing platform.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_run = sub.add_parser("run", help="Run all tests and produce a score report")
    _add_identity_args(p_run)
    p_run.set_defaults(func=cmd_run)

    p_test = sub.add_parser("test", help="Run all unit tests only")
    p_test.set_defaults(func=cmd_test)

    p_score = sub.add_parser("score", help="Compute and output the score report")
    _add_identity_args(p_score)
    p_score.set_defaults(func=cmd_score)

    p_demo = sub.add_parser("demo", help="Run example calls of all data processing functions")
    p_demo.set_defaults(func=cmd_demo)
    return parser


def _add_identity_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--employee-id", default=None, help="Employee ID of the submitter")
    p.add_argument("--name", default=None, help="Name of the submitter")
    p.add_argument("--format", dest="format", choices=["text", "json"], default="text",
                   help="Score output format (default: text)")
    p.add_argument("--output-dir", default=str(scoring.REPORTS_DIR), help="Directory for report files")
    p.add_argument("--no-write", action="store_true", help="Do not write a report file")


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
