#!/usr/bin/env python3
"""Command-line entry point for the data processing and testing platform.

Examples:
    python src/main.py                       # demo + scoring (default: all)
    python src/main.py demo
    python src/main.py test
    python src/main.py score --id E1001 --name "Alice"
"""

import argparse
import json
import os
import re
import sys
import unittest

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")
DEFAULT_REPORT_DIR = os.path.join(PROJECT_ROOT, "reports")

for _path in (SRC_DIR, PROJECT_ROOT):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import utils  # noqa: E402
import scoring  # noqa: E402


def _safe_name(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", text).strip("_") or "anonymous"


def run_demo() -> int:
    """Run a demonstration of every utility function."""
    print("== Data Processing Demo ==")
    print("compare_numbers(3, 5)           ->", utils.compare_numbers(3, 5))
    print("compare_numbers(5, 5)           ->", utils.compare_numbers(5, 5))
    print("compare_numbers(7, 5)           ->", utils.compare_numbers(7, 5))

    evens = utils.filter_data(range(10), lambda x: x % 2 == 0)
    print("filter_data(range(10), even)    ->", evens)

    add10 = utils.create_adder(10)
    print("create_adder(10)(5)             ->", add10(5))

    print("extract_unique([3,1,3,2,1])     ->",
          utils.extract_unique([3, 1, 3, 2, 1]))

    nested = {"a": [1, {"b": 1}], "c": (1, 2)}
    print("recursive_replace(nested,1,'X') ->",
          utils.recursive_replace(nested, 1, "X"))

    print("batch_map_replace(['cat','dog'],",
          "{'cat': 'feline', 'dog': 'canine'}) ->",
          utils.batch_map_replace(["cat", "dog"],
                                  {"cat": "feline", "dog": "canine"}))
    return 0


def run_tests() -> int:
    """Run all unit tests in tests/ with verbose output."""
    suite = unittest.defaultTestLoader.discover(
        TESTS_DIR, pattern="test*.py", top_level_dir=TESTS_DIR)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


def run_score(args) -> int:
    """Score all modules, print the table, and archive the report."""
    report = scoring.evaluate(TESTS_DIR)
    identity = {"employee_id": args.employee_id, "name": args.name}
    report["identity"] = identity

    scoring.print_report(report, identity)

    if not args.no_report:
        os.makedirs(args.report_dir, exist_ok=True)
        stamp = report["generated_at"].replace(":", "").replace("-", "")
        who = _safe_name(args.employee_id or args.name or "anonymous")
        path = os.path.join(args.report_dir, f"score_{who}_{stamp}.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2, ensure_ascii=False)
        print(f"\nReport saved to: {path}")

    return 0 if report["all_passed"] else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Data processing and automated testing platform.")
    parser.add_argument(
        "command", nargs="?", default="all",
        choices=["all", "demo", "test", "score"],
        help="all: demo + score (default); demo: show examples; "
             "test: run unit tests verbosely; score: score modules")
    parser.add_argument("--id", "--employee-id", dest="employee_id",
                        default=None, help="Employee ID of the submitter")
    parser.add_argument("--name", default=None,
                        help="Name of the submitter")
    parser.add_argument("--report-dir", default=DEFAULT_REPORT_DIR,
                        help="Directory for archived JSON reports")
    parser.add_argument("--no-report", action="store_true",
                        help="Do not write a JSON report file")
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)

    if args.command == "demo":
        return run_demo()
    if args.command == "test":
        return run_tests()
    if args.command == "score":
        return run_score(args)

    # "all"
    run_demo()
    print()
    return run_score(args)


if __name__ == "__main__":
    sys.exit(main())
