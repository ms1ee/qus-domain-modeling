"""Command-line entry point.

Examples:
    python src/main.py                                  # demo + tests + score
    python src/main.py --command test
    python src/main.py --user-id E1001 --name "Alice" --command score
"""

import argparse
import datetime
import os
import re
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(SRC_DIR)
TESTS_DIR = os.path.join(ROOT_DIR, "tests")
REPORTS_DIR = os.path.join(ROOT_DIR, "reports")

if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import utils  # noqa: E402
from scoring import compute_score, format_report, run_tests  # noqa: E402


def build_parser():
    parser = argparse.ArgumentParser(
        description="Data processing and automated testing platform (CLI)."
    )
    parser.add_argument("--user-id", default="anonymous",
                        help="Employee ID or other user identifier for result archiving.")
    parser.add_argument("--name", default="anonymous",
                        help="User name recorded in the score report.")
    parser.add_argument("--command", choices=["all", "demo", "test", "score"], default="all",
                        help="Action to perform (default: all).")
    parser.add_argument("--report-dir", default=REPORTS_DIR,
                        help="Directory where score reports are written.")
    return parser


def run_demo():
    """Print a demonstration of every data processing function."""
    print("== Data processing demo ==")
    print("compare_numbers(3, 5)            ->", utils.compare_numbers(3, 5))
    print("compare_numbers(5, 5)            ->", utils.compare_numbers(5, 5))
    print("compare_numbers(7, 5)            ->", utils.compare_numbers(7, 5))
    print("filter_data([1..6], even)        ->",
          utils.filter_data([1, 2, 3, 4, 5, 6], lambda x: x % 2 == 0))
    add10 = utils.create_adder(10)
    print("create_adder(10)(5)              ->", add10(5))
    print("extract_unique([3,1,3,2,1])      ->", utils.extract_unique([3, 1, 3, 2, 1]))
    print("recursive_replace(nested, 'x', 'y') ->",
          utils.recursive_replace({"a": ["x", {"b": "x"}], "c": "z"}, "x", "y"))
    print("batch_map_replace(list, map)     ->",
          utils.batch_map_replace(["cat", "dog", "fish"], {"cat": "feline", "dog": "canine"}))
    print()


def _safe_name(text):
    return re.sub(r"[^A-Za-z0-9_-]+", "_", str(text)) or "anonymous"


def main(argv=None):
    args = build_parser().parse_args(argv)
    exit_code = 0

    if args.command in ("all", "demo"):
        run_demo()

    if args.command in ("all", "test"):
        print("== Running unit tests ==")
        result = run_tests(TESTS_DIR)
        if not result.wasSuccessful():
            exit_code = 1
        print()

    if args.command in ("all", "score"):
        print("== Computing local score ==")
        score = compute_score(TESTS_DIR)
        report = format_report(score, args.user_id, args.name)
        print(report)

        os.makedirs(args.report_dir, exist_ok=True)
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"score_{_safe_name(args.user_id)}_{_safe_name(args.name)}_{timestamp}.txt"
        path = os.path.join(args.report_dir, filename)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(report + "\n")
        print(f"\nReport saved to: {path}")

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
