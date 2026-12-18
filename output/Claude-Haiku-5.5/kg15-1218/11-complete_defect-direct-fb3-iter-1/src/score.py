"""Local scoring script.

Runs the unit tests in the ``tests/`` directory, computes pass rates per
functional module and an overall total score, prints a report, and optionally
writes the report to a JSON file for archiving.
"""

import json
import os
import sys
import time
import traceback
import unittest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")

if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)


class _OutcomeResult(unittest.TestResult):
    """TestResult that records the status of every individual test."""

    def __init__(self):
        super().__init__()
        self.statuses = {}
        self.failure_details = []

    def addSuccess(self, test):
        super().addSuccess(test)
        self.statuses[test.id()] = "passed"

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self.statuses[test.id()] = "failed"
        self._record_details(test, err, "failure")

    def addError(self, test, err):
        super().addError(test, err)
        self.statuses[test.id()] = "error"
        self._record_details(test, err, "error")

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self.statuses[test.id()] = "skipped"

    def _record_details(self, test, err, kind):
        message = "".join(traceback.format_exception(*err)).strip()
        self.failure_details.append({
            "test": test.id(),
            "kind": kind,
            "message": message,
        })


def discover_tests():
    """Discover test cases under ``tests/``. Raises FileNotFoundError if missing."""
    if not os.path.isdir(TESTS_DIR):
        raise FileNotFoundError(f"tests directory not found: {TESTS_DIR}")
    loader = unittest.TestLoader()
    return loader.discover(start_dir=TESTS_DIR, pattern="test*.py", top_level_dir=TESTS_DIR)


def _iter_tests(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _iter_tests(item)
        else:
            yield item


def _module_name(test):
    """Map a test case to a functional module name, e.g. test_utils -> utils."""
    raw = test.__class__.__module__.split(".")[-1]
    if raw.startswith("test_"):
        return raw[len("test_"):]
    return raw


def compute_report(user_id=None, user_name=None):
    """Run all tests and return a report dictionary."""
    started = time.time()
    report = {
        "user_id": user_id,
        "user_name": user_name,
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(started)),
        "modules": {},
        "total_tests": 0,
        "passed_tests": 0,
        "total_score": 0.0,
        "failures": [],
        "error": None,
    }

    try:
        suite = discover_tests()
    except (FileNotFoundError, ImportError) as exc:
        report["error"] = str(exc)
        return report

    tests = list(_iter_tests(suite))
    result = _OutcomeResult()
    unittest.TestSuite.run(suite, result)

    modules = {}
    for test in tests:
        name = _module_name(test)
        entry = modules.setdefault(name, {"total": 0, "passed": 0, "score": 0.0})
        entry["total"] += 1
        if result.statuses.get(test.id()) == "passed":
            entry["passed"] += 1

    total = 0
    passed = 0
    for name, entry in sorted(modules.items()):
        entry["score"] = round(entry["passed"] / entry["total"] * 100, 2) if entry["total"] else 0.0
        total += entry["total"]
        passed += entry["passed"]

    report["modules"] = modules
    report["total_tests"] = total
    report["passed_tests"] = passed
    report["total_score"] = round(passed / total * 100, 2) if total else 0.0
    report["failures"] = result.failure_details
    report["elapsed_seconds"] = round(time.time() - started, 3)
    return report


def format_report(report):
    """Return a human-readable text representation of a report."""
    lines = []
    lines.append("=" * 60)
    lines.append("Local Score Report")
    lines.append("=" * 60)
    lines.append(f"User ID   : {report.get('user_id') or '-'}")
    lines.append(f"User Name : {report.get('user_name') or '-'}")
    lines.append(f"Timestamp : {report.get('timestamp')}")
    lines.append("-" * 60)

    if report.get("error"):
        lines.append(f"ERROR: {report['error']}")
        lines.append("Total Score: 0.00")
        return "\n".join(lines)

    lines.append(f"{'Module':<25}{'Passed':>10}{'Total':>10}{'Score':>12}")
    for name, entry in report["modules"].items():
        lines.append(f"{name:<25}{entry['passed']:>10}{entry['total']:>10}{entry['score']:>11.2f}%")
    if not report["modules"]:
        lines.append("(no tests found)")
    lines.append("-" * 60)
    lines.append(
        f"Total: {report['passed_tests']}/{report['total_tests']} passed, "
        f"Total Score: {report['total_score']:.2f}"
    )

    if report["failures"]:
        lines.append("-" * 60)
        lines.append("Failures and errors:")
        for item in report["failures"]:
            lines.append(f"[{item['kind'].upper()}] {item['test']}")
            lines.append(item["message"])
            lines.append("")
    return "\n".join(lines)


def run_scoring(user_id=None, user_name=None, output_path=None, stream=None):
    """Compute the score report, print it, optionally save JSON, and return it.

    Returns the report dictionary. Use ``report['total_score'] == 100`` to
    determine a fully passing run.
    """
    out = stream or sys.stdout
    report = compute_report(user_id=user_id, user_name=user_name)
    out.write(format_report(report) + "\n")

    if output_path:
        directory = os.path.dirname(os.path.abspath(output_path))
        os.makedirs(directory, exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2, ensure_ascii=False)
        out.write(f"Report saved to: {output_path}\n")
    return report


def run_tests(verbosity=2):
    """Run the unit tests with a standard text runner. Returns an exit code."""
    try:
        suite = discover_tests()
    except (FileNotFoundError, ImportError) as exc:
        sys.stderr.write(f"ERROR: {exc}\n")
        return 1
    runner = unittest.TextTestRunner(verbosity=verbosity)
    result = runner.run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    report = run_scoring()
    sys.exit(0 if report.get("error") is None and report["total_tests"] > 0
             and report["passed_tests"] == report["total_tests"] else 1)
