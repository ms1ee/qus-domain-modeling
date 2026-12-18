"""Command-line entry point.

Examples:
    python src/main.py --user-id E001 --name Alice
    python src/main.py --user-id E001 --name Alice demo
    python src/main.py --user-id E001 --name Alice test
"""

import argparse
import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import utils  # noqa: E402
from scoring import run_scoring  # noqa: E402


def run_demo():
    """Execute every data processing function with sample inputs and print results."""
    print("=== Numeric Comparator ===")
    print("compare_numbers(1, 2) =", utils.compare_numbers(1, 2))
    print("compare_numbers(5, 5) =", utils.compare_numbers(5, 5))
    print("compare_numbers(3.5, 2) =", utils.compare_numbers(3.5, 2))

    print("\n=== Conditional Filter ===")
    print("filter_data([1, 2, 3, 4], lambda x: x % 2 == 0) =",
          utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))

    print("\n=== Dynamic Adder Generator ===")
    add10 = utils.create_adder(10)
    print("create_adder(10)(5) =", add10(5))
    print("create_adder(10) applied to [1, 2] =", [add10(x) for x in [1, 2]])

    print("\n=== Unique List Extractor ===")
    print("extract_unique(['a', 'b', 'a', 'c', 'b']) =",
          utils.extract_unique(["a", "b", "a", "c", "b"]))

    print("\n=== Recursive Replacer ===")
    nested = {"x": [1, 2, {"y": 2}], "z": (2, 3)}
    print("recursive_replace(nested, 2, 'two') =",
          utils.recursive_replace(nested, 2, "two"))

    print("\n=== Batch Mapper & Replacer ===")
    mapping = {"apple": "fruit", frozenset({"carrot", "pea"}): "vegetable"}
    print("batch_map_replace(['apple', 'carrot', 'rock'], mapping) =",
          utils.batch_map_replace(["apple", "carrot", "rock"], mapping))
    print("batch_map_replace({'k': 'pea'}, mapping) =",
          utils.batch_map_replace({"k": "pea"}, mapping))


def build_parser():
    parser = argparse.ArgumentParser(
        prog="dataplatform",
        description="Local data processing and automated testing platform.",
    )
    parser.add_argument("--user-id", default="anonymous",
                        help="Employee ID or other user identifier used for result archiving.")
    parser.add_argument("--name", default="anonymous",
                        help="User name used for result archiving.")
    parser.add_argument("command", nargs="?", default="all",
                        choices=["demo", "test", "all"],
                        help="demo: run sample functions; test: run tests and score; "
                             "all: both (default).")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    print(f"Identity: {args.name} (ID: {args.user_id})")
    exit_code = 0

    if args.command in ("demo", "all"):
        run_demo()

    if args.command in ("test", "all"):
        print()
        exit_code = run_scoring(user_id=args.user_id, name=args.name)

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
