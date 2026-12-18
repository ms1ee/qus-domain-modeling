"""Command-line entry point.

Usage examples:
    python src/cli.py demo
    python src/cli.py test --employee-id E1001 --name Alice
    python src/cli.py score --employee-id E1001 --name Alice
    python src/cli.py all --employee-id E1001 --name Alice
"""

import argparse
import os
import sys
import unittest

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import utils  # noqa: E402
import scoring  # noqa: E402


def build_parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--employee-id", dest="employee_id", default=None,
                        help="employee ID used to mark the submission")
    common.add_argument("--name", dest="name", default=None,
                        help="user name used to mark the submission")

    parser = argparse.ArgumentParser(
        prog="dataplatform",
        description="Localized data processing and automated testing platform.")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("demo", parents=[common], help="run sample executions of all functions")
    sub.add_parser("test", parents=[common], help="run all unit tests in tests/")
    sub.add_parser("score", parents=[common], help="compute per-module scores and write a report")
    sub.add_parser("all", parents=[common], help="run demo, tests and scoring in one go")
    return parser


def identity_tag(args):
    parts = [p for p in (args.employee_id, args.name) if p]
    return "_".join(parts) if parts else "anonymous"


def run_demo():
    print("== Data processing demo ==")
    print("compare_numbers(3, 5) =", utils.compare_numbers(3, 5))
    print("filter_data([1,2,3,4], lambda x: x % 2 == 0) =",
          utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))
    add10 = utils.create_adder(10)
    print("create_adder(10)(5) =", add10(5))
    print("extract_unique(['a','b','a','c','b']) =",
          utils.extract_unique(["a", "b", "a", "c", "b"]))
    config = {"env": "{{ENV}}", "hosts": ["{{ENV}}", "db"]}
    print("recursive_replace(config, '{{ENV}}', 'prod') =",
          utils.recursive_replace(config, "{{ENV}}", "prod"))
    print("batch_map_replace(['cat', 'dog'], {'cat': 'feline', 'dog': 'canine'}) =",
          utils.batch_map_replace(["cat", "dog"], {"cat": "feline", "dog": "canine"}))
    return 0


def run_tests():
    tests_dir = os.path.join(scoring.ROOT_DIR, "tests")
    print("== Unit tests ==")
    if not os.path.isdir(tests_dir):
        print("tests directory not found:", tests_dir)
        return 1
    suite = unittest.TestLoader().discover(start_dir=tests_dir, pattern="test_*.py",
                                           top_level_dir=tests_dir)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


def run_score(args):
    print("== Scoring ==")
    report, path = scoring.run_scoring(identity_tag(args), args.command)
    print(scoring.format_report(report))
    print("Report written to:", path)
    return 0


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.command == "demo":
        return run_demo()
    if args.command == "test":
        return run_tests()
    if args.command == "score":
        return run_score(args)
    if args.command == "all":
        run_demo()
        test_code = run_tests()
        score_code = run_score(args)
        return test_code if test_code != 0 else score_code
    return 2


if __name__ == "__main__":
    sys.exit(main())
