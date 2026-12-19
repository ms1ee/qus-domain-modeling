"""Command-line entry point for the data processing and testing platform.

Usage examples:
    python src/main.py                       # run demo, tests and scoring
    python src/main.py demo
    python src/main.py test
    python src/main.py score --user-id E001 --user-name Alice --output reports/score.json
    python src/main.py all --user-id E001 --user-name Alice
"""

import argparse
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from utils import (  # noqa: E402
    batch_map_replace,
    compare_numbers,
    create_adder,
    extract_unique,
    filter_data,
    recursive_replace,
)
from scoring import run_scoring, run_tests  # noqa: E402


def run_demo():
    """Execute every utility function with sample data and print results."""
    print("=== Data Processing Demo ===")
    print("compare_numbers(3, 5) =", compare_numbers(3, 5))
    print("compare_numbers(5, 5) =", compare_numbers(5, 5))
    print("compare_numbers(7, 5) =", compare_numbers(7, 5))

    values = [1, -2, 3, -4, 5]
    print("filter_data(positive) =", filter_data(values, lambda x: x > 0))

    add_ten = create_adder(10)
    print("create_adder(10)(5) =", add_ten(5))

    print("extract_unique =", extract_unique([3, 1, 3, 2, 1, 4]))

    config = {"env": "{{ENV}}", "hosts": ["{{ENV}}-a", "{{ENV}}-b"], "port": 8080}
    print("recursive_replace =", recursive_replace(config, "{{ENV}}", "prod"))

    labels = ["red", "green", ["blue", "red"]]
    print("batch_map_replace =", batch_map_replace(labels, {"red": "RED", "blue": "BLUE"}))
    print("=== Demo Complete ===")
    return 0


def build_parser():
    parser = argparse.ArgumentParser(
        description="Data processing and automated testing platform."
    )
    parser.add_argument(
        "command",
        nargs="?",
        default="all",
        choices=["all", "demo", "test", "score"],
        help="Action to perform (default: all)",
    )
    parser.add_argument("--user-id", "--id", dest="user_id", default=None,
                        help="Employee ID or other identity marker")
    parser.add_argument("--user-name", "--name", dest="user_name", default=None,
                        help="User name")
    parser.add_argument("--output", default=None,
                        help="Path to save the JSON score report")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    exit_code = 0
    if args.command in ("all", "demo"):
        run_demo()

    if args.command in ("all", "test"):
        passed = run_tests()
        if not passed:
            exit_code = 1

    if args.command in ("all", "score"):
        report = run_scoring(
            user_id=args.user_id,
            user_name=args.user_name,
            output=args.output,
        )
        if report["total_tests"] == 0 or report["passed_tests"] != report["total_tests"]:
            exit_code = exit_code or 1

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
