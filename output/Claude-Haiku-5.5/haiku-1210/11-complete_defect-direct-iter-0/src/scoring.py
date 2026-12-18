"""Local test execution and score statistics.

Runs the unit tests in the tests/ directory, computes per-module pass rates
and an overall total score, and can archive the report with the user's
identity.
"""

import json
import os
import re
import sys
import time
import unittest
from collections import OrderedDict

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")
REPORT_DIR = os.path.join(PROJECT_ROOT, "reports")

if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)


def _flatten(suite):
    """Yield all leaf test cases of a (possibly nested) test suite."""
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _flatten(item)
        else:
            yield item


def _module_name(test) -> str:
    return type(test).__module__


def run_tests(tests_dir: str = TESTS_DIR, verbosity: int = 1, stream=None):
    """Discover and run tests. Returns (result, suite)."""
    if stream is None:
        stream = sys.stdout
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=tests_dir, pattern="test*.py",
                            top_level_dir=tests_dir)
    runner = unittest.TextTestRunner(stream=stream, verbosity=verbosity)
    result = runner.run(suite)
    return result, suite


def compute_score(result: unittest.TestResult, suite: unittest.TestSuite) -> dict:
    """Build a score report from a finished test run.

    Per-module score = passed / total * 100 (skipped and failed/errored tests
    are not counted as passed). Total score = mean of module scores.
    """
    failed_ids = {id(t) for t, _ in result.failures + result.errors}
    skipped_ids = {id(t) for t, _ in result.skipped}

    modules: "OrderedDict[str, dict]" = OrderedDict()
    for test in _flatten(suite):
        name = _module_name(test)
        stats = modules.setdefault(name, {"total": 0, "passed": 0,
                                          "failed": 0, "skipped": 0})
        stats["total"] += 1
        if id(test) in failed_ids:
            stats["failed"] += 1
        elif id(test) in skipped_ids:
            stats["skipped"] += 1
        else:
            stats["passed"] += 1

    module_scores = OrderedDict()
    for name, stats in modules.items():
        total = stats["total"]
        pass_rate = (stats["passed"] / total) if total else 0.0
        module_scores[name] = {
            **stats,
            "pass_rate": round(pass_rate * 100, 2),
            "score": round(pass_rate * 100, 2),
        }

    if module_scores:
        total_score = round(
            sum(m["score"] for m in module_scores.values()) / len(module_scores), 2
        )
    else:
        total_score = 0.0

    return {
        "modules": module_scores,
        "total_tests": result.testsRun,
        "total_score": total_score,
    }


def format_report(report: dict, employee_id: str = "", name: str = "") -> str:
    """Render a human-readable score table."""
    lines = []
    lines.append("=" * 64)
    lines.append("Local Score Report")
    if employee_id or name:
        lines.append(f"Employee ID: {employee_id or '-'}    Name: {name or '-'}")
    lines.append("=" * 64)
    lines.append(f"{'Module':<36}{'Total':>7}{'Pass':>7}{'Fail':>7}{'Score':>9}")
    lines.append("-" * 64)
    for mod, m in report["modules"].items():
        lines.append(f"{mod:<36}{m['total']:>7}{m['passed']:>7}"
                     f"{m['failed']:>7}{m['score']:>9.2f}")
    lines.append("-" * 64)
    lines.append(f"{'TOTAL':<36}{report['total_tests']:>7}{'':>14}"
                 f"{report['total_score']:>9.2f}")
    lines.append("=" * 64)
    return "\n".join(lines)


def _safe(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]+", "_", text).strip("_") or "anonymous"


def archive_report(report: dict, employee_id: str, name: str,
                   report_dir: str = REPORT_DIR) -> str:
    """Write the report as JSON under report_dir and return the file path."""
    os.makedirs(report_dir, exist_ok=True)
    timestamp = time.strftime("%Y%m%d_%H%M%S")
    filename = f"{_safe(employee_id)}_{_safe(name)}_{timestamp}.json"
    path = os.path.join(report_dir, filename)
    payload = {
        "employee_id": employee_id,
        "name": name,
        "timestamp": timestamp,
        **report,
    }
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)
    return path


def evaluate(verbosity: int = 1, tests_dir: str = TESTS_DIR):
    """Run tests and compute the score. Returns (result, report)."""
    result, suite = run_tests(tests_dir=tests_dir, verbosity=verbosity)
    report = compute_score(result, suite)
    return result, report
