"""Local scoring: runs the unit test suite and computes per-module pass rates."""

import json
import os
import unittest
from datetime import datetime
from typing import Any, Dict, Iterator


def _iter_cases(suite: unittest.TestSuite) -> Iterator[unittest.TestCase]:
    """Flatten a (possibly nested) test suite into individual test cases."""
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _iter_cases(item)
        else:
            yield item


def _module_name(case: unittest.TestCase) -> str:
    """Determine the test module name a test case belongs to."""
    if type(case).__name__ == "_FailedTest":
        # Import failures are reported under the name of the module that failed to import.
        return str(getattr(case, "_testMethodName", "unknown")).split(".")[-1]
    return case.__class__.__module__.split(".")[-1]


def evaluate(tests_dir: str) -> Dict[str, Any]:
    """Discover and run all tests under tests_dir and compute scores.

    Returns a dict with keys:
        modules: {module_name: {total, passed, failed, score}}
        total_tests, passed_tests, total_score (percentage, 0-100)

    Raises:
        FileNotFoundError: if tests_dir does not exist.
    """
    if not os.path.isdir(tests_dir):
        raise FileNotFoundError(f"tests directory not found: {tests_dir}")

    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=tests_dir, top_level_dir=tests_dir)

    modules: Dict[str, Dict[str, Any]] = {}
    for case in _iter_cases(suite):
        name = _module_name(case)
        entry = modules.setdefault(name, {"total": 0, "passed": 0, "failed": []})
        result = unittest.TestResult()
        case.run(result)
        entry["total"] += 1
        if result.wasSuccessful() and not result.skipped:
            entry["passed"] += 1
        else:
            entry["failed"].append(case.id())

    total_tests = 0
    passed_tests = 0
    for entry in modules.values():
        total_tests += entry["total"]
        passed_tests += entry["passed"]
        entry["score"] = round(100.0 * entry["passed"] / entry["total"], 2) if entry["total"] else 0.0

    total_score = round(100.0 * passed_tests / total_tests, 2) if total_tests else 0.0
    return {
        "modules": modules,
        "total_tests": total_tests,
        "passed_tests": passed_tests,
        "total_score": total_score,
    }


def build_report(tests_dir: str, user_id=None, name=None) -> Dict[str, Any]:
    """Evaluate tests and attach submitter identity and timestamp."""
    report = evaluate(tests_dir)
    report["user_id"] = user_id
    report["name"] = name
    report["generated_at"] = datetime.now().isoformat(timespec="seconds")
    return report


def format_report(report: Dict[str, Any]) -> str:
    """Render a human-readable score report."""
    lines = [
        "=" * 60,
        "Local Score Report",
        "=" * 60,
        f"Name:         {report.get('name') or '-'}",
        f"User ID:      {report.get('user_id') or '-'}",
        f"Generated at: {report.get('generated_at', '-')}",
        "-" * 60,
        f"{'Module':<32}{'Passed':>10}{'Total':>8}{'Score':>10}",
        "-" * 60,
    ]
    for module, entry in sorted(report["modules"].items()):
        lines.append(
            f"{module:<32}{entry['passed']:>10}{entry['total']:>8}{entry['score']:>9.2f}%"
        )
    lines.append("-" * 60)
    lines.append(
        f"{'TOTAL':<32}{report['passed_tests']:>10}{report['total_tests']:>8}"
        f"{report['total_score']:>9.2f}%"
    )
    failed = [f for entry in report["modules"].values() for f in entry["failed"]]
    if failed:
        lines.append("Failed tests:")
        lines.extend(f"  - {test_id}" for test_id in failed)
    lines.append("=" * 60)
    return "\n".join(lines)


def save_report(report: Dict[str, Any], path: str) -> None:
    """Save the report as JSON, creating parent directories as needed."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, ensure_ascii=False)
