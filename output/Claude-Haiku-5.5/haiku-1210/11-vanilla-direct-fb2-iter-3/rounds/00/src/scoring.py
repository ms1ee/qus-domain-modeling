"""Local scoring: runs the unit tests in the tests/ directory and reports pass rates."""

import io
import json
import os
import sys
import time
import unittest

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(SRC_DIR)
TESTS_DIR = os.path.join(ROOT_DIR, "tests")

if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)


def _flatten(suite):
    """Yield all individual test cases from a (possibly nested) suite."""
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _flatten(item)
        else:
            yield item


def run_scoring(employee_id=None, name=None):
    """Run all tests and compute per-module and total scores.

    Returns a dict containing identity info, per-module statistics,
    total pass counts and the total score (0-100).
    """
    started = time.time()
    loader = unittest.TestLoader()
    if os.path.isdir(TESTS_DIR):
        suite = loader.discover(start_dir=TESTS_DIR, pattern="test*.py", top_level_dir=TESTS_DIR)
    else:
        suite = unittest.TestSuite()

    test_cases = list(_flatten(suite))
    stream = io.StringIO()
    runner = unittest.TextTestRunner(stream=stream, verbosity=0)
    result = runner.run(suite) if test_cases else None

    failed_ids = set()
    if result is not None:
        for test, _ in list(result.failures) + list(result.errors):
            failed_ids.add(test.id())
        for test, _ in result.skipped:
            failed_ids.add(test.id())

    modules = {}
    for case in test_cases:
        module_name = type(case).__module__
        if module_name.startswith("tests."):
            module_name = module_name[len("tests."):]
        entry = modules.setdefault(module_name, {"total": 0, "passed": 0, "failed": []})
        entry["total"] += 1
        if case.id() in failed_ids:
            entry["failed"].append(case.id())
        else:
            entry["passed"] += 1

    total = sum(m["total"] for m in modules.values())
    passed = sum(m["passed"] for m in modules.values())

    module_reports = {}
    for name_key, entry in sorted(modules.items()):
        rate = (entry["passed"] / entry["total"] * 100.0) if entry["total"] else 0.0
        module_reports[name_key] = {
            "total": entry["total"],
            "passed": entry["passed"],
            "pass_rate": round(rate, 2),
            "failed_tests": entry["failed"],
        }

    total_score = round(passed / total * 100.0, 2) if total else 0.0

    return {
        "employee_id": employee_id,
        "name": name,
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "duration_seconds": round(time.time() - started, 3),
        "modules": module_reports,
        "total_tests": total,
        "passed_tests": passed,
        "total_score": total_score,
        "all_passed": total > 0 and passed == total,
    }


def format_report(report):
    """Return a human-readable text report for a scoring result."""
    lines = []
    lines.append("=" * 60)
    lines.append("Local Score Report")
    lines.append("=" * 60)
    lines.append(f"Employee ID : {report.get('employee_id') or '-'}")
    lines.append(f"Name        : {report.get('name') or '-'}")
    lines.append(f"Timestamp   : {report.get('timestamp')}")
    lines.append("-" * 60)
    if not report["modules"]:
        lines.append("No tests found in the tests/ directory.")
    for module_name, info in report["modules"].items():
        lines.append(
            f"{module_name:<35} {info['passed']:>3}/{info['total']:<3} "
            f"pass rate {info['pass_rate']:6.2f}%"
        )
        for failed in info["failed_tests"]:
            lines.append(f"    FAILED: {failed}")
    lines.append("-" * 60)
    lines.append(f"Passed tests: {report['passed_tests']}/{report['total_tests']}")
    lines.append(f"TOTAL SCORE : {report['total_score']:.2f} / 100")
    lines.append("=" * 60)
    return "\n".join(lines)


def save_report(report, path):
    """Write the scoring result as JSON to ``path``."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
