"""Command-line entry point for the data processing and testing platform.

Usage examples:
    python src/main.py                       # run demo, tests and scoring
    python src/main.py run                   # demo only
    python src/main.py test                  # unit tests only
    python src/main.py --employee-id 1001 --name "Alice" score --output reports/alice.json
"""

import argparse
import sys
import unittest
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import scoring  # noqa: E402
import utils  # noqa: E402

TESTS_DIR = scoring.DEFAULT_TESTS_DIR


def build_parser():
    parser = argparse.ArgumentParser(
        prog="dataplatform",
        description="Local data processing and automated testing platform.",
    )
    parser.add_argument("--employee-id", default=None, help="submitter employee ID")
    parser.add_argument("--name", default=None, help="submitter name")

    sub = parser.add_subparsers(dest="command", metavar="COMMAND")
    sub.add_parser("run", help="run a demo of the data processing functions")
    sub.add_parser("test", help="run all unit tests")

    score_parser = sub.add_parser("score", help="run tests and print local scores")
    score_parser.add_argument("--output", default=None, help="write JSON report to this file")
    score_parser.add_argument("--tests-dir", default=str(TESTS_DIR), help="tests directory")

    all_parser = sub.add_parser("all", help="run demo, tests and scoring (default)")
    all_parser.add_argument("--output", default=None, help="write JSON report to this file")
    all_parser.add_argument("--tests-dir", default=str(TESTS_DIR), help="tests directory")
    return parser


def describe_identity(args):
    name = args.name or "anonymous"
    employee_id = args.employee_id or "N/A"
    return {"employee_id": args.employee_id, "name": args.name,
            "label": f"{name} (ID: {employee_id})"}


def cmd_run(_args):
    print("== Data processing demo ==")
    print("compare_numbers(3, 5)            ->", utils.compare_numbers(3, 5))
    print("compare_numbers(2.5, 2.5)        ->", utils.compare_numbers(2.5, 2.5))
    print("filter_data([1,-2,3], x>0)       ->", utils.filter_data([1, -2, 3], lambda x: x > 0))
    add5 = utils.create_adder(5)
    print("create_adder(5)(10)              ->", add5(10))
    print("extract_unique([1,2,1,3,2])      ->", utils.extract_unique([1, 2, 1, 3, 2]))
    print("recursive_replace(nested, 'x','y') ->",
          utils.recursive_replace({"a": [1, "x", {"b": "x"}]}, "x", "y"))
    print("batch_map_replace(list, mapping) ->",
          utils.batch_map_replace(["cat", "dog", "cat"], {"cat": "feline", "dog": "canine"}))
    return 0


def cmd_test(args):
    tests_dir = Path(getattr(args, "tests_dir", TESTS_DIR))
    suite = unittest.TestLoader().discover(
        start_dir=str(tests_dir),
        pattern=scoring.TEST_PATTERN,
        top_level_dir=str(tests_dir),
    )
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


def cmd_score(args, identity):
    tests_dir = Path(getattr(args, "tests_dir", TESTS_DIR))
    report = scoring.build_report(identity, tests_dir)
    print(scoring.format_report(report))
    output = getattr(args, "output", None)
    if output:
        path = scoring.write_json(report, output)
        print(f"JSON report written to: {path}")
    return 0


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    command = args.command or "all"
    identity = describe_identity(args)
    print(f"Submitted by: {identity['label']}")

    if command == "run":
        return cmd_run(args)
    if command == "test":
        return cmd_test(args)
    if command == "score":
        return cmd_score(args, identity)
    # "all"
    cmd_run(args)
    print()
    test_rc = cmd_test(args)
    print()
    cmd_score(args, identity)
    return test_rc


if __name__ == "__main__":
    sys.exit(main())
