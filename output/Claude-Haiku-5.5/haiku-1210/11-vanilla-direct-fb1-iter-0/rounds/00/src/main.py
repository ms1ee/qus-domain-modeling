"""Command-line entry point.

Usage (from the project root):
    python -m src.main --user-id E001 --name "Alice"
    python -m src.main --user-id E001 --name "Alice" --demo
"""

import argparse
import sys

from src.utils import (
    batch_map_replace,
    compare_numbers,
    create_adder,
    extract_unique,
    filter_data,
    recursive_replace,
)


def build_parser():
    parser = argparse.ArgumentParser(
        description="Localized data processing utilities."
    )
    parser.add_argument("--user-id", dest="user_id", default="anonymous",
                        help="Employee ID or user identifier for result archiving.")
    parser.add_argument("--name", dest="name", default="unknown",
                        help="Name of the submitting user.")
    parser.add_argument("--demo", action="store_true",
                        help="Run a demonstration of every utility function.")
    return parser


def run_demo():
    lines = []
    lines.append(f"compare_numbers(1, 2) = {compare_numbers(1, 2)}")
    lines.append(f"compare_numbers(2, 2) = {compare_numbers(2, 2)}")
    lines.append(f"compare_numbers(3, 2) = {compare_numbers(3, 2)}")
    lines.append(
        "filter_data([1, 2, 3, 4], lambda x: x % 2 == 0) = "
        f"{filter_data([1, 2, 3, 4], lambda x: x % 2 == 0)}"
    )
    add5 = create_adder(5)
    lines.append(f"create_adder(5)(10) = {add5(10)}")
    lines.append(
        "extract_unique([3, 1, 3, 2, 1]) = "
        f"{extract_unique([3, 1, 3, 2, 1])}"
    )
    lines.append(
        "recursive_replace({'a': [1, 2, {'b': 2}]}, 2, 'X') = "
        f"{recursive_replace({'a': [1, 2, {'b': 2}]}, 2, 'X')}"
    )
    lines.append(
        "batch_map_replace(['cat', 'dog', 'bird'], {('cat', 'dog'): 'pet', 'bird': 'wild'}) = "
        f"{batch_map_replace(['cat', 'dog', 'bird'], {('cat', 'dog'): 'pet', 'bird': 'wild'})}"
    )
    return lines


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    print(f"Submitted by: {args.name} (ID: {args.user_id})")
    if args.demo:
        for line in run_demo():
            print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
