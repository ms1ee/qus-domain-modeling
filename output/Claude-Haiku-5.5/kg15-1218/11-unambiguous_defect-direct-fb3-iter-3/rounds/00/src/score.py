"""Local scoring script.

Discovers and runs the unit tests in the tests/ directory, computes a pass rate
for each module, a total score (average of module scores), prints a report,
and archives the result as JSON under reports/.

Usage:
    python src/score.py [--user-id ID] [--name NAME] [--report-dir DIR]
"""

import argparse
import datetime
import json
import os
import re
import sys
import unittest

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(ROOT_DIR, "src")
TESTS_DIR = os.path.join(ROOT_DIR, "tests")
DEFAULT_REPORT_DIR = os.path.join(ROOT_DIR, "reports")

if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)


def _flatten(suite):
    """Yield all individual test cases contained in a (possibly nested) suite."""
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _flatten(item)
        else:
            yield item


def _module_name(test):
    """Return a short module name for a test case, e.g. 'utils' for 'tests.test_utils'."""
    full = type(test).__module__ or "unknown"
    last = full.split(".")[-1]
    return re.sub(r"^test_", "", last)


def run_tests(tests_dir=TESTS_DIR, root_dir=ROOT_DIR):
    """Run all tests and return a dict with per-module statistics.

    Returns:
        dict: {module_name: {"total": int, "passed": int, "failed": int, "score": float}}
    """
    if not os.path.isdir(tests_dir):
        return {}

    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=tests_dir, top_level_dir=root_dir)
    tests = list(_flatten(suite))

    result = unittest.TestResult()
    suite.run(result)

    failed_ids = set()
    for test, _ in result.failures:
        failed_ids.add(test.id())
    for test, _ in result.errors:
        failed_ids.add(test.id())
    skipped_ids = {test.id() for test, _ in result.skipped}

    stats = {}
    for test in tests:
        module = _module_name(test)
        entry = stats.setdefault(
            module, {"total": 0, "passed": 0, "failed": 0, "score": 0.0}
        )
        entry["total"] += 1
        test_id = test.id()
        if test_id in failed_ids:
            entry["failed"] += 1
        elif test_id not in skipped_ids:
            entry["passed"] += 1

    for entry in stats.values():
        if entry["total"]:
            entry["score"] = round(entry["passed"] / entry["total"] * 100.0, 2)
    return stats


def compute_total_score(stats):
    """Total score is the equal-weight average of module scores (0 if no modules)."""
    if not stats:
        return 0.0
    return round(sum(m["score"] for m in stats.values()) / len(stats), 2)


def _safe_name(text):
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", text).strip("_") or "anonymous"


def print_report(stats, total_score, user_id, name):
    print("=" * 60)
    print("Local Score Report")
    print(f"User ID : {user_id or '-'}")
    print(f"Name    : {name or '-'}")
    print("-" * 60)
    if not stats:
        print("No tests were found in the tests/ directory.")
    else:
        print(f"{'Module':<20}{'Total':>8}{'Passed':>8}{'Failed':>8}{'Score':>12}")
        for module in sorted(stats):
            m = stats[module]
            print(
                f"{module:<20}{m['total']:>8}{m['passed']:>8}"
                f"{m['failed']:>8}{m['score']:>11.2f}%"
            )
    print("-" * 60)
    print(f"Total Score: {total_score:.2f} / 100")
    print("=" * 60)


def save_report(report_dir, stats, total_score, user_id, name):
    os.makedirs(report_dir, exist_ok=True)
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    file_name = f"score_{_safe_name(user_id or 'anonymous')}_{timestamp}.json"
    path = os.path.join(report_dir, file_name)
    payload = {
        "user_id": user_id,
        "name": name,
        "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
        "modules": stats,
        "total_score": total_score,
    }
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)
    return path


def run_scoring(user_id=None, name=None, report_dir=DEFAULT_REPORT_DIR):
    """Run tests, print the report, archive it, and return the total score."""
    stats = run_tests()
    total = compute_total_score(stats)
    print_report(stats, total, user_id, name)
    path = save_report(report_dir, stats, total, user_id, name)
    print(f"Report saved to: {path}")
    return total


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run tests and compute local score.")
    parser.add_argument("--user-id", default=None, help="Employee ID or user identifier")
    parser.add_argument("--name", default=None, help="User name")
    parser.add_argument(
        "--report-dir", default=DEFAULT_REPORT_DIR, help="Directory for JSON reports"
    )
    args = parser.parse_args(argv)
    run_scoring(args.user_id, args.name, args.report_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
