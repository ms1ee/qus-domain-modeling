"""Command-line entry point for the data processing and testing platform.

Usage examples:
    python src/main.py run
    python src/main.py test
    python src/main.py score --user-id E1001 --name "Alice"
    python src/main.py all --user-id E1001 --name "Alice"
"""

import argparse
import os
import sys
import unittest
import io
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import utils  # noqa: E402
import scoring  # noqa: E402


def run_demo():
    """Execute every data processing function and print the results."""
    print("== Numeric Comparator ==")
    print("compare_numbers(1, 2) =", utils.compare_numbers(1, 2))
    print("compare_numbers(2, 2) =", utils.compare_numbers(2, 2))
    print("compare_numbers(3, 2) =", utils.compare_numbers(3, 2))

    print("== Conditional Filter ==")
    print("filter_data([1,2,3,4], lambda x: x % 2 == 0) =",
          utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))

    print("== Dynamic Adder Generator ==")
    add5 = utils.create_adder(5)
    print("create_adder(5)(10) =", add5(10))

    print("== Unique List Extractor ==")
    print("extract_unique(['a','b','a','c']) =",
          utils.extract_unique(["a", "b", "a", "c"]))

    print("== Recursive Replacer ==")
    nested = {"x": [1, {"y": 1}], "z": 2}
    print("recursive_replace(nested, 1, 'one') =",
          utils.recursive_replace(nested, 1, "one"))

    print("== Batch Mapper & Replacer ==")
    print("batch_map_replace(['cat','dog'], {'cat':'feline','dog':'canine'}) =",
          utils.batch_map_replace(["cat", "dog"], {"cat": "feline", "dog": "canine"}))
    return 0


def run_tests():
    """Run all unit tests in tests/ and print a summary."""
    tests_dir = scoring.TESTS_DIR
    files = scoring.discover_test_files(tests_dir)
    if not files:
        print(f"No test files found in {tests_dir}")
        return 1
    results = scoring.evaluate(tests_dir)
    failed = sum(r["failed"] + r["errors"] for r in results)
    total = sum(r["total"] for r in results)
    passed = sum(r["passed"] for r in results)
    print(f"Tests run: {total}, passed: {passed}, failed/errors: {failed}")
    for r in results:
        status = "OK" if r["failed"] == 0 and r["errors"] == 0 else "FAIL"
        print(f"  [{status}] {r['module']}: {r['passed']}/{r['total']}")
        if r["load_error"]:
            print(f"        load error: {r['load_error']}")
    return 0 if failed == 0 else 1


def run_score(user_id, name):
    """Run tests, compute scores, print the table, and archive the report."""
    report, saved, table = scoring.run_scoring(user_id=user_id, name=name)
    identity = f"user_id={user_id or '-'} name={name or '-'}"
    print(f"Scoring for {identity}")
    print(table)
    print(f"Report saved to: {saved}")
    return 0


def build_parser():
    identity = argparse.ArgumentParser(add_help=False)
    identity.add_argument("--user-id", dest="user_id", default=os.environ.get("USER_ID"),
                          help="employee ID or user identifier")
    identity.add_argument("--name", dest="name", default=None,
                          help="user display name")

    parser = argparse.ArgumentParser(
        prog="dataplatform",
        description="Local data processing and automated testing platform.",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("run", parents=[identity], help="run all data processing functions")
    sub.add_parser("test", parents=[identity], help="run all unit tests")
    sub.add_parser("score", parents=[identity], help="run tests and output scores")
    sub.add_parser("all", parents=[identity], help="run functions, tests and scoring")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "run":
        return run_demo()
    if args.command == "test":
        return run_tests()
    if args.command == "score":
        return run_score(args.user_id, args.name)
    if args.command == "all":
        code = run_demo()
        code_tests = run_tests()
        code_score = run_score(args.user_id, args.name)
        return code or code_tests or code_score
    parser.error("unknown command")
    return 2


if __name__ == "__main__":
    sys.exit(main())
