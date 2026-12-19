"""Command-line entry point.

Usage (from the project root):
    python -m src demo  [--employee-id ID] [--name NAME]
    python -m src test  [--employee-id ID] [--name NAME]
    python -m src score [--employee-id ID] [--name NAME]
    python -m src all   [--employee-id ID] [--name NAME]
"""

import argparse
import os
import sys
import unittest

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
for _p in (_HERE, _ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import utils  # noqa: E402
import scoring  # noqa: E402


def run_demo():
    print("== Numeric Comparator ==")
    print("compare_numbers(1, 2) =", utils.compare_numbers(1, 2))
    print("compare_numbers(2, 2) =", utils.compare_numbers(2, 2))
    print("compare_numbers(3, 2) =", utils.compare_numbers(3, 2))

    print("== Conditional Filter ==")
    values = [1, -2, 3, -4, 5]
    print("filter_data positives  =", utils.filter_data(values, lambda x: x > 0))
    print("drop_data positives    =", utils.drop_data(values, lambda x: x > 0))

    print("== Dynamic Adder Generator ==")
    add10 = utils.create_adder(10)
    print("create_adder(10)(5) =", add10(5))

    print("== Unique List Extractor ==")
    print("extract_unique =", utils.extract_unique(["a", "b", "a", "c", "b", "d"]))

    print("== Recursive Replacer ==")
    config = {"host": "old", "ports": [old_port := 80, 443], "nested": {"x": "old"}}
    print("recursive_replace =", utils.recursive_replace(config, "old", "new"))
    print("recursive_replace (port) =", utils.recursive_replace(config, old_port, 8080))

    print("== Batch Mapper & Replacer ==")
    print("batch_map_replace =", utils.batch_map_replace(
        ["red", "green", "blue"], {"red": "R", "green": "G"}))
    return 0


def run_tests():
    tests_dir = os.path.join(_ROOT, "tests")
    if not os.path.isdir(tests_dir):
        print("No tests/ directory found.")
        return 1
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=tests_dir, pattern="test_*.py", top_level_dir=tests_dir)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


def build_parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--employee-id", default="anonymous",
                        help="Employee ID used to tag and archive results")
    common.add_argument("--name", default="unknown", help="Participant name")

    parser = argparse.ArgumentParser(
        prog="python -m src",
        description="Data processing and automated testing platform.")
    sub = parser.add_subparsers(dest="command", required=True)
    for cmd, helptext in (
        ("demo", "Run demonstration of all data processing functions"),
        ("test", "Run all unit tests"),
        ("score", "Run tests per module and produce a score report"),
        ("all", "Run demo, tests and scoring in one go"),
    ):
        sub.add_parser(cmd, parents=[common], help=helptext)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    code = 0
    if args.command in ("demo", "all"):
        code |= run_demo()
    if args.command in ("test", "all"):
        code |= run_tests()
    if args.command in ("score", "all"):
        scoring.run_scoring(employee_id=args.employee_id, name=args.name)
    return code


if __name__ == "__main__":
    sys.exit(main())
