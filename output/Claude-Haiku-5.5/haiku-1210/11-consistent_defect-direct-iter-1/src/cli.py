"""Command-line entry point.

Usage examples (run from the project root):
    python -m src.cli
    python -m src.cli --user-id E1001 --name "Alice" --mode test
    python -m src.cli --mode score --user-id E1001 --name Alice --report-dir reports
"""

import argparse
import datetime
import json
import os
import sys
import unittest

from src import scoring
from src.utils import (
    batch_map_replace,
    compare_numbers,
    create_adder,
    extract_unique,
    filter_data,
    recursive_replace,
)


def run_demo():
    """Print examples of every utility function."""
    print("[demo] compare_numbers(1, 2) =", compare_numbers(1, 2))
    print("[demo] compare_numbers(2, 2) =", compare_numbers(2, 2))
    print("[demo] compare_numbers(3, 2) =", compare_numbers(3, 2))
    print("[demo] filter_data([1,2,3,4], even) =",
          filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))
    add5 = create_adder(5)
    print("[demo] create_adder(5)(10) =", add5(10))
    print("[demo] extract_unique([1,2,2,3,1,4]) =", extract_unique([1, 2, 2, 3, 1, 4]))
    print("[demo] recursive_replace({'a': [1, 'x', {'b': 'x'}]}, 'x', 'y') =",
          recursive_replace({"a": [1, "x", {"b": "x"}]}, "x", "y"))
    print("[demo] batch_map_replace(['cat', 'dog'], {'cat': 'feline'}) =",
          batch_map_replace(["cat", "dog"], {"cat": "feline"}))
    return 0


def run_tests(tests_dir=scoring.TESTS_DIR):
    """Discover and run all unit tests; return True if all passed."""
    scoring._ensure_path()
    if not os.path.isdir(tests_dir):
        print(f"[test] tests directory not found: {tests_dir}")
        return False
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=tests_dir, pattern="test_*.py", top_level_dir=tests_dir)
    runner = unittest.TextTestRunner(verbosity=2)
    outcome = runner.run(suite)
    return outcome.wasSuccessful()


def run_score(identity, report_dir):
    """Compute scores, print the report and archive it as JSON."""
    scores = scoring.compute_scores()
    print(scoring.format_report(identity, scores))

    if report_dir:
        os.makedirs(report_dir, exist_ok=True)
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_id = "".join(c if c.isalnum() or c in "-_" else "_" for c in identity["user_id"])
        path = os.path.join(report_dir, f"{safe_id}_{timestamp}.json")
        record = {
            "user_id": identity["user_id"],
            "name": identity["name"],
            "timestamp": timestamp,
            "total_score": scores["total_score"],
            "modules": scores["modules"],
        }
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(record, fh, indent=2, ensure_ascii=False)
        print(f"Report archived to: {path}")
    return scores


def build_parser():
    parser = argparse.ArgumentParser(
        description="Data processing and automated testing platform."
    )
    parser.add_argument("--mode", choices=["all", "demo", "test", "score"], default="all",
                        help="What to run (default: all).")
    parser.add_argument("--user-id", default="anonymous", help="Employee ID or identifier.")
    parser.add_argument("--name", default="unknown", help="Submitter name.")
    parser.add_argument("--report-dir", default=os.path.join(scoring.PROJECT_ROOT, "reports"),
                        help="Directory for archived JSON reports.")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    identity = {"user_id": args.user_id, "name": args.name}
    print(f"Submitter: {identity['name']} (ID: {identity['user_id']})")

    exit_code = 0
    if args.mode in ("all", "demo"):
        exit_code |= run_demo() or 0
    if args.mode in ("all", "test"):
        if not run_tests():
            exit_code = 1
    if args.mode in ("all", "score"):
        run_score(identity, args.report_dir)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
