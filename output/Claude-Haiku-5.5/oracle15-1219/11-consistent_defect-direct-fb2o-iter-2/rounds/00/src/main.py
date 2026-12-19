"""Command-line entry point.

Examples:
    python src/main.py run --user-id E001 --name Alice
    python src/main.py test
    python src/main.py score --user-id E001 --name Alice --output reports/score.json
    python src/main.py demo
"""

import argparse
import sys
import unittest
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
ROOT_DIR = SRC_DIR.parent
TESTS_DIR = ROOT_DIR / "tests"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from utils import (  # noqa: E402
    batch_map_replace,
    compare_numbers,
    create_adder,
    extract_unique,
    filter_data,
    recursive_replace,
)
import scoring  # noqa: E402


def print_identity(args):
    if args.name or args.user_id:
        print(f"Submitted by: {args.name or '-'} (ID: {args.user_id or '-'})")


def run_demo():
    print("=== Numeric Comparator ===")
    print("compare_numbers(1, 2) =", compare_numbers(1, 2))
    print("compare_numbers(2, 2) =", compare_numbers(2, 2))
    print("compare_numbers(3, 2) =", compare_numbers(3, 2))

    print("\n=== Conditional Filter ===")
    print("filter_data([1, 2, 3, 4], lambda x: x % 2 == 0) =",
          filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))

    print("\n=== Dynamic Adder Generator ===")
    add10 = create_adder(10)
    print("create_adder(10)(5) =", add10(5))

    print("\n=== Unique List Extractor ===")
    print("extract_unique(['a', 'b', 'a', 'c']) =",
          extract_unique(["a", "b", "a", "c"]))

    print("\n=== Recursive Replacer ===")
    config = {"host": "$ENV", "ports": [80, "$ENV"], "nested": {"k": "$ENV"}}
    print("recursive_replace(config, '$ENV', 'prod') =",
          recursive_replace(config, "$ENV", "prod"))

    print("\n=== Batch Mapper & Replacer ===")
    labels = {"A": "Alpha", "B": "Beta"}
    print("batch_map_replace(['A', 'B', 'C'], labels) =",
          batch_map_replace(["A", "B", "C"], labels))
    return 0


def run_tests():
    if not TESTS_DIR.exists():
        print(f"Tests directory not found: {TESTS_DIR}")
        return 1
    suite = unittest.TestLoader().discover(
        start_dir=str(TESTS_DIR), top_level_dir=str(TESTS_DIR)
    )
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


def build_parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--user-id", dest="user_id", help="Employee ID or user identifier")
    common.add_argument("--name", help="Submitter name")

    parser = argparse.ArgumentParser(
        prog="main.py",
        description="Data processing and automated testing platform.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("demo", parents=[common], help="Run demonstration of all functions")
    sub.add_parser("test", parents=[common], help="Run all unit tests")

    score_p = sub.add_parser("score", parents=[common], help="Compute local score report")
    score_p.add_argument("--output", help="Path to save the JSON score report")

    sub.add_parser("run", parents=[common], help="Run demo, then all unit tests")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    print_identity(args)

    if args.command == "demo":
        return run_demo()
    if args.command == "test":
        return run_tests()
    if args.command == "score":
        return scoring.run_scoring(user_id=args.user_id, name=args.name, output=args.output)
    if args.command == "run":
        code = run_demo()
        print()
        test_code = run_tests()
        return test_code if test_code else code
    parser.error("unknown command")
    return 2


if __name__ == "__main__":
    sys.exit(main())
