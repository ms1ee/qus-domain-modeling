"""Local scoring script.

Runs the unit tests located in the ``tests/`` directory, computes per-module
pass rates and a total score, prints a detailed report and archives it as JSON
under ``reports/`` together with the user identity.

Usage:
    python src/score.py --id E001 --name Alice
"""

import argparse
import datetime as _dt
import json
import os
import re
import sys
import unittest
from collections import OrderedDict

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")
REPORT_DIR = os.path.join(PROJECT_ROOT, "reports")

if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)


def discover_tests():
    """Discover all test cases under ``tests/``."""
    if not os.path.isdir(TESTS_DIR):
        return unittest.TestSuite()
    loader = unittest.TestLoader()
    return loader.discover(start_dir=TESTS_DIR, pattern="test_*.py", top_level_dir=TESTS_DIR)


def run_tests(verbosity=2):
    """Run all tests with a text runner. Returns True if everything passed."""
    suite = discover_tests()
    runner = unittest.TextTestRunner(verbosity=verbosity)
    result = runner.run(suite)
    return result.wasSuccessful()


def _flatten(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _flatten(item)
        else:
            yield item


def _module_label(test):
    module_name = type(test).__module__.split(".")[-1]
    return re.sub(r"^test_", "", module_name)


def evaluate():
    """Run every test case individually and compute module-level statistics.

    Returns:
        dict with keys: modules (OrderedDict label -> stats), total_score,
        total_cases, passed_cases, failed_tests.
    """
    modules = OrderedDict()
    failed_tests = []
    for test in _flatten(discover_tests()):
        if not isinstance(test, unittest.TestCase):
            continue
        label = _module_label(test)
        entry = modules.setdefault(label, {"total": 0, "passed": 0, "score": 0.0})
        result = unittest.TestResult()
        test.run(result)
        entry["total"] += 1
        ok = result.wasSuccessful() and not result.skipped
        if ok:
            entry["passed"] += 1
        else:
            failed_tests.append(test.id())

    module_scores = []
    total_cases = 0
    passed_cases = 0
    for label, entry in modules.items():
        rate = (entry["passed"] / entry["total"] * 100.0) if entry["total"] else 0.0
        entry["score"] = round(rate, 2)
        module_scores.append(rate)
        total_cases += entry["total"]
        passed_cases += entry["passed"]

    total_score = round(sum(module_scores) / len(module_scores), 2) if module_scores else 0.0
    return {
        "modules": modules,
        "total_score": total_score,
        "total_cases": total_cases,
        "passed_cases": passed_cases,
        "failed_tests": failed_tests,
    }


def _safe(text):
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", str(text)) or "anonymous"


def build_report(user_id, name, evaluation):
    return {
        "user_id": user_id,
        "name": name,
        "timestamp": _dt.datetime.now().isoformat(timespec="seconds"),
        "modules": {
            label: {
                "total": stats["total"],
                "passed": stats["passed"],
                "score": stats["score"],
            }
            for label, stats in evaluation["modules"].items()
        },
        "total_score": evaluation["total_score"],
        "total_cases": evaluation["total_cases"],
        "passed_cases": evaluation["passed_cases"],
        "failed_tests": evaluation["failed_tests"],
    }


def write_report(report):
    """Archive the report as JSON under reports/. Returns the file path."""
    os.makedirs(REPORT_DIR, exist_ok=True)
    stamp = _dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = "score_{}_{}.json".format(_safe(report["user_id"]), stamp)
    path = os.path.join(REPORT_DIR, filename)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
    return path


def print_report(report):
    print("=" * 60)
    print("Local Score Report")
    print("=" * 60)
    print("User ID   : {}".format(report["user_id"]))
    print("Name      : {}".format(report["name"]))
    print("Timestamp : {}".format(report["timestamp"]))
    print("-" * 60)
    print("{:<20}{:>8}{:>8}{:>12}".format("Module", "Total", "Passed", "Score"))
    for label, stats in report["modules"].items():
        print("{:<20}{:>8}{:>8}{:>11.2f}%".format(label, stats["total"], stats["passed"], stats["score"]))
    print("-" * 60)
    print("Passed cases : {}/{}".format(report["passed_cases"], report["total_cases"]))
    print("TOTAL SCORE  : {:.2f} / 100".format(report["total_score"]))
    if report["failed_tests"]:
        print("Failed tests:")
        for test_id in report["failed_tests"]:
            print("  - {}".format(test_id))
    print("=" * 60)


def run_scoring(user_id="anonymous", name="anonymous"):
    """Evaluate, print and archive the score. Returns (report, report_path)."""
    evaluation = evaluate()
    report = build_report(user_id, name, evaluation)
    print_report(report)
    path = write_report(report)
    print("Report saved to: {}".format(path))
    return report, path


def build_parser():
    parser = argparse.ArgumentParser(description="Run tests and compute local score.")
    parser.add_argument("--id", dest="user_id", default="anonymous", help="Employee ID or user identifier")
    parser.add_argument("--name", dest="name", default="anonymous", help="User name")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    run_scoring(args.user_id, args.name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
