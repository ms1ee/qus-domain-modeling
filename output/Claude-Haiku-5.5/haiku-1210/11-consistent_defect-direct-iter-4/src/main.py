"""Command-line entry point for the data processing and testing platform.

Examples:
    python src/main.py
    python src/main.py --mode test
    python src/main.py --mode score --employee-id E1001 --name "Alice"
"""

import argparse
import json
import re
import sys
import unittest
from datetime import datetime
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SRC_DIR.parent
TESTS_DIR = PROJECT_ROOT / "tests"
REPORTS_DIR = PROJECT_ROOT / "reports"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from scoring import format_report, run_scoring  # noqa: E402
from utils import (  # noqa: E402
    batch_map_replace,
    compare_numbers,
    create_adder,
    extract_unique,
    filter_data,
    recursive_replace,
)


def run_demo():
    """Print a short demonstration of every utility function."""
    print("== Demo: Data Processing Module ==")
    print("compare_numbers(3, 5)            ->", compare_numbers(3, 5))
    print("compare_numbers(5, 5)            ->", compare_numbers(5, 5))
    print("compare_numbers(7, 5)            ->", compare_numbers(7, 5))
    print("filter_data([1,2,3,4], even)     ->",
          filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))
    add10 = create_adder(10)
    print("create_adder(10)(5)              ->", add10(5))
    print("extract_unique([1,2,2,3,1,4])    ->", extract_unique([1, 2, 2, 3, 1, 4]))
    template = {"greeting": "hello", "items": ["hello", {"msg": "hello"}]}
    print("recursive_replace(template)      ->",
          recursive_replace(template, "hello", "hi"))
    print("batch_map_replace(['a','b'])     ->",
          batch_map_replace(["a", "b", "c"], {"a": "A", "b": "B"}))


def run_tests():
    """Run the unit tests in tests/ and return True if all passed."""
    if not TESTS_DIR.is_dir():
        print(f"No tests directory found at {TESTS_DIR}")
        return False
    if str(SRC_DIR) not in sys.path:
        sys.path.insert(0, str(SRC_DIR))
    suite = unittest.TestLoader().discover(str(TESTS_DIR))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return result.wasSuccessful()


def _safe_name(text):
    return re.sub(r"[^A-Za-z0-9_-]+", "_", text) or "anonymous"


def run_score(employee_id, name, report_dir):
    """Compute the score report, print it, and archive it as JSON."""
    report = run_scoring(TESTS_DIR, SRC_DIR, employee_id=employee_id, name=name)
    print(format_report(report))

    report_dir = Path(report_dir)
    report_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"{_safe_name(employee_id or 'anonymous')}_{stamp}.json"
    path = report_dir / filename
    with path.open("w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2, ensure_ascii=False)
    print(f"Report archived to: {path}")

    all_passed = report["total_tests"] > 0 and report["total_passed"] == report["total_tests"]
    return all_passed


def build_parser():
    parser = argparse.ArgumentParser(
        description="Data processing and automated testing platform."
    )
    parser.add_argument(
        "--mode",
        choices=["all", "demo", "test", "score"],
        default="all",
        help="all: demo + score (default); demo: show examples; "
             "test: run unit tests; score: run tests and archive score report.",
    )
    parser.add_argument("--employee-id", "--id", dest="employee_id", default=None,
                        help="Employee ID used to identify the submission.")
    parser.add_argument("--name", default=None, help="Submitter name.")
    parser.add_argument("--report-dir", default=str(REPORTS_DIR),
                        help="Directory where JSON score reports are archived.")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    ok = True

    if args.mode in ("all", "demo"):
        run_demo()

    if args.mode == "test":
        ok = run_tests()

    if args.mode in ("all", "score"):
        ok = run_score(args.employee_id, args.name, args.report_dir)

    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
