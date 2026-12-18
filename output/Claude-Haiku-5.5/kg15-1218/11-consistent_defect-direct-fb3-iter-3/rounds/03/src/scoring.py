"""Local scoring: runs the unit test suite and reports per-module pass rates."""

import json
import os
import sys
import unittest
from datetime import datetime

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
DEFAULT_TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")

if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)


def discover_suite(tests_dir=None):
    """Discover all test_*.py files in tests_dir and return a unittest suite."""
    tests_dir = tests_dir or DEFAULT_TESTS_DIR
    if not os.path.isdir(tests_dir):
        raise FileNotFoundError(f"tests directory not found: {tests_dir}")
    loader = unittest.TestLoader()
    return loader.discover(
        start_dir=tests_dir, pattern="test_*.py", top_level_dir=tests_dir
    )


def _flatten(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _flatten(item)
        else:
            yield item


def _module_label(module_name):
    last = module_name.split(".")[-1]
    if last.startswith("test_"):
        return last[len("test_"):]
    return last


def build_report(tests_dir=None, user_id=None, name=None):
    """Run all tests and build a score report.

    Returns a dict with identity, per-module statistics, total passed/total and
    total score (0-100).
    """
    suite = discover_suite(tests_dir)
    cases = list(_flatten(suite))
    case_ids = {case.id() for case in cases}

    result = unittest.TestResult()
    suite.run(result)

    failing = result.failures + result.errors
    failed_ids = {test.id() for test, _ in failing}

    modules = {}
    for case in cases:
        label = _module_label(case.__class__.__module__)
        entry = modules.setdefault(label, {"total": 0, "passed": 0})
        entry["total"] += 1
        if case.id() not in failed_ids:
            entry["passed"] += 1

    # Failures not tied to a test case (e.g. import or class setup errors).
    for test, _ in failing:
        if test.id() not in case_ids:
            entry = modules.setdefault("setup_errors", {"total": 0, "passed": 0})
            entry["total"] += 1

    total = sum(m["total"] for m in modules.values())
    passed = sum(m["passed"] for m in modules.values())

    module_scores = {}
    for label, stats in sorted(modules.items()):
        rate = (stats["passed"] / stats["total"] * 100) if stats["total"] else 0.0
        module_scores[label] = {
            "total": stats["total"],
            "passed": stats["passed"],
            "pass_rate": round(rate, 2),
        }

    total_score = round(passed / total * 100, 2) if total else 0.0

    return {
        "user_id": user_id,
        "name": name,
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "modules": module_scores,
        "passed": passed,
        "total": total,
        "total_score": total_score,
    }


def format_report(report):
    """Return a human-readable text representation of a report."""
    lines = []
    lines.append("=" * 50)
    lines.append("Score Report")
    lines.append("=" * 50)
    lines.append(f"User ID : {report.get('user_id') or '-'}")
    lines.append(f"Name    : {report.get('name') or '-'}")
    lines.append(f"Time    : {report.get('timestamp')}")
    lines.append("-" * 50)
    lines.append(f"{'Module':<20}{'Passed':>10}{'Total':>10}{'Pass %':>10}")
    for label, stats in report["modules"].items():
        lines.append(
            f"{label:<20}{stats['passed']:>10}{stats['total']:>10}"
            f"{stats['pass_rate']:>10.2f}"
        )
    lines.append("-" * 50)
    lines.append(
        f"Total: {report['passed']}/{report['total']} passed, "
        f"score = {report['total_score']:.2f}/100"
    )
    lines.append("=" * 50)
    return "\n".join(lines)


def save_report(report, path):
    """Save the report as JSON at path, creating parent directories if needed."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
    return path


if __name__ == "__main__":
    from cli import main as cli_main

    sys.exit(cli_main(["score"] + sys.argv[1:]))
