"""Local score feedback: runs the unit test suite and reports pass rates per module."""

import json
import os
import sys
import unittest

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

DEFAULT_TESTS_DIR = os.path.join(os.path.dirname(_HERE), "tests")


def _flatten(suite):
    """Yield individual test cases from a (possibly nested) test suite."""
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _flatten(item)
        else:
            yield item


def _module_key(test):
    """Map a test case to a module name such as 'utils' for test_utils.py."""
    module_name = type(test).__module__ or "unknown"
    last = module_name.split(".")[-1]
    if last.startswith("test_"):
        last = last[len("test_"):]
    return last


def run_scoring(employee_id=None, name=None, tests_dir=DEFAULT_TESTS_DIR):
    """Run all tests in tests_dir and return a score report dictionary."""
    report = {
        "employee_id": employee_id,
        "name": name,
        "modules": {},
        "total_tests": 0,
        "passed_tests": 0,
        "total_score": 0.0,
        "errors": [],
    }

    if not os.path.isdir(tests_dir):
        report["errors"].append(f"tests directory not found: {tests_dir}")
        return report

    loader = unittest.TestLoader()
    try:
        suite = loader.discover(
            start_dir=tests_dir, pattern="test*.py", top_level_dir=tests_dir
        )
    except Exception as exc:  # pragma: no cover - defensive
        report["errors"].append(f"failed to load tests: {exc}")
        return report

    modules = {}
    for test in _flatten(suite):
        key = _module_key(test)
        entry = modules.setdefault(
            key, {"total": 0, "passed": 0, "failed": []}
        )
        result = unittest.TestResult()
        try:
            test.run(result)
            ok = result.wasSuccessful() and not result.skipped
        except Exception:  # pragma: no cover - defensive
            ok = False
        test_id = test.id()
        entry["total"] += 1
        if ok:
            entry["passed"] += 1
        else:
            entry["failed"].append(test_id)

    total = 0
    passed = 0
    for key in sorted(modules):
        entry = modules[key]
        total += entry["total"]
        passed += entry["passed"]
        entry["pass_rate"] = round(
            entry["passed"] / entry["total"] * 100, 2
        ) if entry["total"] else 0.0
        report["modules"][key] = entry

    report["total_tests"] = total
    report["passed_tests"] = passed
    report["total_score"] = round(passed / total * 100, 2) if total else 0.0
    return report


def format_report(report):
    """Return a human-readable text version of a score report."""
    lines = []
    lines.append("=" * 60)
    lines.append("Score Report")
    lines.append(f"Employee ID: {report.get('employee_id') or '-'}")
    lines.append(f"Name       : {report.get('name') or '-'}")
    lines.append("=" * 60)
    for key, entry in report["modules"].items():
        lines.append(
            f"[{key}] passed {entry['passed']}/{entry['total']} "
            f"score {entry['pass_rate']:.2f}"
        )
        for test_id in entry["failed"]:
            lines.append(f"    FAILED: {test_id}")
    for err in report.get("errors", []):
        lines.append(f"ERROR: {err}")
    lines.append("-" * 60)
    lines.append(
        f"Total: passed {report['passed_tests']}/{report['total_tests']} "
        f"total score {report['total_score']:.2f}"
    )
    lines.append("=" * 60)
    return "\n".join(lines)


def write_report(report, output_path):
    """Write the report as JSON to output_path, creating parent directories."""
    parent = os.path.dirname(os.path.abspath(output_path))
    os.makedirs(parent, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2, ensure_ascii=False)
