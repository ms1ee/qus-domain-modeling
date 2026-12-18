"""Local scoring script.

Runs the unit tests in the tests/ directory, computes per-module pass rates,
derives a total score (equal weight per module, 0-100 scale), prints a
detailed report and archives it as JSON in the reports directory.

Usage:
    python src/score.py [--user-id ID] [--name NAME]
                        [--tests-dir DIR] [--output-dir DIR]
"""

import argparse
import datetime
import json
import os
import re
import sys
import unittest

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(SRC_DIR)
DEFAULT_TESTS_DIR = os.path.join(ROOT_DIR, "tests")
DEFAULT_OUTPUT_DIR = os.path.join(ROOT_DIR, "reports")

if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)


def _flatten_suite(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _flatten_suite(item)
        else:
            yield item


def _module_key(test_case):
    """Map a test case to its functional module name (e.g. test_utils -> utils)."""
    module_name = type(test_case).__module__.split(".")[-1]
    return re.sub(r"^test_", "", module_name)


def evaluate(tests_dir=DEFAULT_TESTS_DIR):
    """Run the tests and return a report dictionary."""
    loader = unittest.TestLoader()
    suite = loader.discover(
        start_dir=tests_dir, pattern="test_*.py", top_level_dir=tests_dir
    )
    cases = list(_flatten_suite(suite))

    result = unittest.TestResult()
    suite.run(result)

    failed_ids = set()
    for test, _ in list(result.failures) + list(result.errors):
        # Subtest ids look like "<case id> (<params>)"; keep the case id.
        failed_ids.add(test.id().split(" ")[0])

    modules = {}
    for case in cases:
        key = _module_key(case)
        stats = modules.setdefault(key, {"total": 0, "passed": 0, "failed": 0})
        stats["total"] += 1
        if case.id() in failed_ids:
            stats["failed"] += 1
        else:
            stats["passed"] += 1

    module_scores = {}
    for key, stats in sorted(modules.items()):
        rate = stats["passed"] / stats["total"] if stats["total"] else 0.0
        module_scores[key] = {
            "total_tests": stats["total"],
            "passed_tests": stats["passed"],
            "failed_tests": stats["failed"],
            "pass_rate": round(rate * 100, 2),
            "score": round(rate * 100, 2),
        }

    if module_scores:
        total_score = sum(m["score"] for m in module_scores.values()) / len(module_scores)
    else:
        total_score = 0.0

    return {
        "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
        "tests_run": result.testsRun,
        "modules": module_scores,
        "total_score": round(total_score, 2),
    }


def format_report(report, user_id=None, name=None):
    lines = []
    lines.append("=" * 60)
    lines.append("Local Score Report")
    if user_id or name:
        lines.append(f"User ID: {user_id or '-'}    Name: {name or '-'}")
    lines.append(f"Time: {report['timestamp']}")
    lines.append("=" * 60)
    lines.append(f"{'Module':<20}{'Total':>8}{'Passed':>8}{'Failed':>8}{'Score':>10}")
    lines.append("-" * 60)
    for key, m in report["modules"].items():
        lines.append(
            f"{key:<20}{m['total_tests']:>8}{m['passed_tests']:>8}"
            f"{m['failed_tests']:>8}{m['score']:>10.2f}"
        )
    lines.append("-" * 60)
    lines.append(f"Total tests run: {report['tests_run']}")
    lines.append(f"TOTAL SCORE: {report['total_score']:.2f} / 100")
    lines.append("=" * 60)
    return "\n".join(lines)


def _safe(text):
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", str(text)) or "anonymous"


def save_report(report, output_dir, user_id=None, name=None):
    """Archive the report as JSON and return the file path."""
    os.makedirs(output_dir, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"score_{_safe(user_id or 'anonymous')}_{stamp}.json"
    path = os.path.join(output_dir, filename)
    payload = dict(report)
    payload["user_id"] = user_id
    payload["name"] = name
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)
    return path


def build_parser():
    parser = argparse.ArgumentParser(description="Run tests and compute local score.")
    parser.add_argument("--user-id", default=None, help="Employee ID or user identifier")
    parser.add_argument("--name", default=None, help="User name")
    parser.add_argument("--tests-dir", default=DEFAULT_TESTS_DIR, help="Test directory")
    parser.add_argument("--output-dir", default=DEFAULT_OUTPUT_DIR, help="Report directory")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    report = evaluate(args.tests_dir)
    print(format_report(report, args.user_id, args.name))
    path = save_report(report, args.output_dir, args.user_id, args.name)
    print(f"Report saved to: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
