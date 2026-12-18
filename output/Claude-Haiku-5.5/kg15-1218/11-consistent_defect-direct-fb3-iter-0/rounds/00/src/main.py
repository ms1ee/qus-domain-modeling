"""Command-line entry point for the data processing and testing platform.

Examples:
    python src/main.py
    python src/main.py --command test
    python src/main.py --user-id E1001 --name "Alice" --report report.json
"""

import argparse
import os
import sys
import unittest

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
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
from scoring import TESTS_DIR, run_scoring  # noqa: E402


def run_demo():
    """Print examples of every data processing function."""
    print("== Numeric comparator ==")
    print("compare_numbers(1, 2) =", compare_numbers(1, 2))
    print("compare_numbers(5, 5) =", compare_numbers(5, 5))
    print("compare_numbers(9.5, 3) =", compare_numbers(9.5, 3))

    print("\n== Conditional filter ==")
    logs = ["ERROR disk full", "INFO started", "WARN slow", "INFO done"]
    print("keep INFO lines:", filter_data(logs, lambda s: s.startswith("INFO")))
    print("drop INFO lines:", filter_data(logs, lambda s: not s.startswith("INFO")))

    print("\n== Dynamic adder ==")
    add10 = create_adder(10)
    print("add10(5) =", add10(5))

    print("\n== Unique list extractor ==")
    print("extract_unique([1, 2, 2, 3, 1, 4]) =", extract_unique([1, 2, 2, 3, 1, 4]))

    print("\n== Recursive replacer ==")
    config = {"host": "$HOST", "ports": [8080, "$HOST"], "nested": {"name": "$HOST"}}
    print("recursive_replace(config, '$HOST', 'db.local') =",
          recursive_replace(config, "$HOST", "db.local"))

    print("\n== Batch mapper & replacer ==")
    labels = ["red", "green", ["blue", "red"]]
    print("batch_map_replace(labels, {'red': 'R', 'green': 'G'}) =",
          batch_map_replace(labels, {"red": "R", "green": "G"}))
    print()


def run_tests_verbose():
    """Run all unit tests in tests/ with verbose output. Returns True on success."""
    if SRC_DIR not in sys.path:
        sys.path.insert(0, SRC_DIR)
    suite = unittest.TestLoader().discover(TESTS_DIR, pattern="test_*.py")
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return result.wasSuccessful()


def build_parser():
    parser = argparse.ArgumentParser(
        description="Localized data processing and automated testing platform."
    )
    parser.add_argument("--command", choices=["all", "demo", "test", "score"],
                        default="all",
                        help="all: demo + scoring; demo: show examples; "
                             "test: run unit tests verbosely; score: run tests and score.")
    parser.add_argument("--user-id", default="anonymous",
                        help="Employee ID or other user identifier.")
    parser.add_argument("--name", default="", help="User name.")
    parser.add_argument("--report", default=None,
                        help="Optional path to write the JSON score report.")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    ok = True

    if args.command in ("all", "demo"):
        run_demo()

    if args.command == "test":
        ok = run_tests_verbose()

    if args.command in ("all", "score"):
        report = run_scoring(
            user_id=args.user_id,
            name=args.name,
            report_path=args.report,
            tests_dir=TESTS_DIR,
        )
        ok = report["total_score"] >= report["max_score"]

    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
