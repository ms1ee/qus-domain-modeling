"""Local scoring: runs the unit tests in tests/ and computes module pass rates."""

import datetime
import io
import json
import os
import unittest
from collections import OrderedDict

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")
DEFAULT_OUTPUT_DIR = os.path.join(PROJECT_ROOT, "score_reports")
TOTAL_SCORE = 100.0


def _flatten_suite(suite):
    """Yield every individual TestCase in a (possibly nested) suite."""
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _flatten_suite(item)
        else:
            yield item


def _module_name(test):
    """Map a test case to a functional module name (e.g. test_utils -> utils)."""
    module = test.__class__.__module__.split(".")[-1]
    if module.startswith("test_"):
        module = module[len("test_"):]
    return module


def run_scoring(identity=None, output_dir=None, stream=None):
    """Run all tests, print a score report and save it as JSON.

    Args:
        identity: optional dict with keys ``user_id`` and ``name``.
        output_dir: directory where the JSON report is written.
        stream: text stream for human-readable output (defaults to stdout).

    Returns:
        The report dictionary.
    """
    import sys

    out = stream if stream is not None else sys.stdout
    identity = identity or {}
    output_dir = output_dir or DEFAULT_OUTPUT_DIR

    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=TESTS_DIR, top_level_dir=TESTS_DIR)
    cases = list(_flatten_suite(suite))

    runner = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0)
    result = runner.run(suite)

    failed_ids = set()
    for test, _ in list(result.failures) + list(result.errors):
        failed_ids.add(test.id())

    # Count total and passed tests per module.
    modules = OrderedDict()
    for case in cases:
        name = _module_name(case)
        stats = modules.setdefault(name, {"total": 0, "passed": 0})
        stats["total"] += 1
        if case.id() not in failed_ids:
            stats["passed"] += 1

    # Each module carries an equal share of the total score.
    module_count = len(modules) or 1
    weight = TOTAL_SCORE / module_count

    module_reports = []
    total_score = 0.0
    for name, stats in modules.items():
        rate = stats["passed"] / stats["total"] if stats["total"] else 0.0
        score = round(rate * weight, 2)
        total_score += score
        module_reports.append(
            {
                "module": name,
                "total_tests": stats["total"],
                "passed_tests": stats["passed"],
                "pass_rate": round(rate * 100, 2),
                "max_score": round(weight, 2),
                "score": score,
            }
        )

    total_score = round(total_score, 2)
    timestamp = datetime.datetime.now().isoformat(timespec="seconds")
    report = {
        "timestamp": timestamp,
        "user_id": identity.get("user_id"),
        "name": identity.get("name"),
        "tests_run": result.testsRun,
        "tests_failed": len(failed_ids),
        "modules": module_reports,
        "total_score": total_score,
        "max_total_score": TOTAL_SCORE,
    }

    _print_report(report, out)
    _save_report(report, output_dir)
    return report


def _print_report(report, out):
    out.write("\n========== Score Report ==========\n")
    if report["user_id"] or report["name"]:
        out.write(f"User ID : {report['user_id'] or '-'}\n")
        out.write(f"Name    : {report['name'] or '-'}\n")
    out.write(f"Time    : {report['timestamp']}\n")
    out.write(f"{'Module':<15}{'Passed':>10}{'Total':>8}{'Rate(%)':>10}{'Score':>10}\n")
    for m in report["modules"]:
        out.write(
            f"{m['module']:<15}{m['passed_tests']:>10}{m['total_tests']:>8}"
            f"{m['pass_rate']:>10.2f}{m['score']:>7.2f}/{m['max_score']:.0f}\n"
        )
    out.write("-----------------------------------\n")
    out.write(f"Total score: {report['total_score']:.2f} / {report['max_total_score']:.0f}\n")
    out.write("===================================\n")


def _save_report(report, output_dir):
    os.makedirs(output_dir, exist_ok=True)
    user_part = report["user_id"] or "anonymous"
    safe_user = "".join(c if c.isalnum() or c in "-_" else "_" for c in str(user_part))
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    path = os.path.join(output_dir, f"score_{safe_user}_{stamp}.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
    return path
