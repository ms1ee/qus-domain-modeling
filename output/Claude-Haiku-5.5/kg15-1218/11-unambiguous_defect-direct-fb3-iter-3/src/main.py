"""Command-line entry point.

Runs a demonstration of every data processing function and then runs the
automated tests with local scoring. Supports identity marking via arguments.

Usage:
    python src/main.py [--user-id ID] [--name NAME]
                       [--skip-demo] [--skip-score] [--report-dir DIR]
"""

import argparse
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import score  # noqa: E402
import utils  # noqa: E402


def run_demo():
    """Execute each data processing function with sample inputs and print results."""
    print("=== Data Processing Demo ===")
    print("compare_numbers(3, 5)          ->", utils.compare_numbers(3, 5))
    print("compare_numbers(5, 5)          ->", utils.compare_numbers(5, 5))
    print("compare_numbers(7, 5)          ->", utils.compare_numbers(7, 5))

    values = [1, 5, 10, 15, 20]
    print(
        "filter_data(values, x > 8)     ->",
        utils.filter_data(values, lambda x: x > 8),
    )

    add_10 = utils.create_adder(10)
    print("create_adder(10)(5)            ->", add_10(5))

    print(
        "extract_unique([1,2,2,3,1])    ->",
        utils.extract_unique([1, 2, 2, 3, 1]),
    )

    config = {"env": "{{ENV}}", "nested": ["{{ENV}}", {"deep": "{{ENV}}"}]}
    print(
        "recursive_replace(config)      ->",
        utils.recursive_replace(config, "{{ENV}}", "prod"),
    )

    codes = ["A", "B", "C"]
    print(
        "batch_map_replace(codes)       ->",
        utils.batch_map_replace(codes, {"A": "Alpha", "B": "Beta"}),
    )
    print(
        "batch_map_replace(dict)        ->",
        utils.batch_map_replace({"k": "A"}, {"A": "Alpha"}),
    )
    print("=== Demo Complete ===")


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Data processing platform: demo, tests and local scoring."
    )
    parser.add_argument("--user-id", default=None, help="Employee ID or user identifier")
    parser.add_argument("--name", default=None, help="User name")
    parser.add_argument("--skip-demo", action="store_true", help="Skip the function demo")
    parser.add_argument("--skip-score", action="store_true", help="Skip tests and scoring")
    parser.add_argument(
        "--report-dir",
        default=score.DEFAULT_REPORT_DIR,
        help="Directory for JSON score reports",
    )
    args = parser.parse_args(argv)

    if args.user_id or args.name:
        print(f"Submitted by: {args.user_id or '-'} {args.name or ''}".rstrip())

    if not args.skip_demo:
        run_demo()

    if not args.skip_score:
        total = score.run_scoring(args.user_id, args.name, args.report_dir)
        return 0 if total >= 100.0 else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
