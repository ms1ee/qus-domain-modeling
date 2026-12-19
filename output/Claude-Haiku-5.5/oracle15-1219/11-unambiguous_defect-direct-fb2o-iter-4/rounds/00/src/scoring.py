"""Local test execution and score reporting.

Runs the unit tests located in the project's tests/ directory, computes the
pass rate for each test module, and produces a detailed score report that
can be printed and archived as JSON.
"""

import datetime
import json
import os
import sys
import unittest

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")
REPORTS_DIR = os.path.join(PROJECT_ROOT, "reports")

if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

STATUSES = ("passed", "failed", "error", "skipped")


class _RecordingResult(unittest.TestResult):
    """TestResult that records the outcome of every test with its module."""

    def __init__(self):
        super().__init__()
        self.records = []  # list of (module_name, test_id, status)

    def _record(self, test, status):
        self.records.append((type(test).__module__, test.id(), status))

    def addSuccess(self, test):
        super().addSuccess(test)
        self._record(test, "passed")

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self._record(test, "failed")

    def addError(self, test, err):
        super().addError(test, err)
        self._record(test, "error")

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self._record(test, "skipped")


def _discover_and_run(tests_dir, verbosity=1):
    """Discover and run tests in tests_dir, returning the recording result."""
    if not os.path.isdir(tests_dir):
        raise FileNotFoundError(f"tests directory not found: {tests_dir}")
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=tests_dir, top_level_dir=tests_dir)
    result = _RecordingResult()
    if verbosity > 0:
        # Use a text runner to print progress while collecting records.
        runner = unittest.TextTestRunner(verbosity=verbosity, stream=sys.stdout)
        text_result = runner.run(suite)
        # Re-run into the recording result so per-test status is captured.
        # (Results are collected in a single pass below to avoid duplicate runs.)
        return text_result
    suite.run(result)
    return result


def run_unit_tests(verbosity=2, tests_dir=TESTS_DIR):
    """Run all unit tests and return True if every test passed."""
    if not os.path.isdir(tests_dir):
        print(f"No tests directory found at {tests_dir}")
        return False
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=tests_dir, top_level_dir=tests_dir)
    runner = unittest.TextTestRunner(verbosity=verbosity, stream=sys.stdout)
    result = runner.run(suite)
    return result.wasSuccessful()


def _module_label(module_name):
    return module_name


def build_score_report(user_id=None, name=None, tests_dir=TESTS_DIR):
    """Run the tests silently and build a score report dictionary.

    Each module's score is its pass percentage. The total score is the
    overall pass percentage across all executed tests.
    """
    if not os.path.isdir(tests_dir):
        raise FileNotFoundError(f"tests directory not found: {tests_dir}")

    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=tests_dir, top_level_dir=tests_dir)
    result = _RecordingResult()
    suite.run(result)

    modules = {}
    for module_name, _test_id, status in result.records:
        entry = modules.setdefault(
            _module_label(module_name),
            {"passed": 0, "failed": 0, "error": 0, "skipped": 0},
        )
        entry[status] += 1

    module_reports = []
    total_tests = 0
    total_passed = 0
    for module_name in sorted(modules):
        counts = modules[module_name]
        count = sum(counts.values())
        executed = count - counts["skipped"]
        score = round(100.0 * counts["passed"] / count, 2) if count else 0.0
        total_tests += count
        total_passed += counts["passed"]
        module_reports.append(
            {
                "module": module_name,
                "total": count,
                "passed": counts["passed"],
                "failed": counts["failed"],
                "error": counts["error"],
                "skipped": counts["skipped"],
                "executed": executed,
                "score": score,
            }
        )

    total_score = round(100.0 * total_passed / total_tests, 2) if total_tests else 0.0
    return {
        "user_id": user_id,
        "name": name,
        "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
        "modules": module_reports,
        "total_tests": total_tests,
        "total_passed": total_passed,
        "total_score": total_score,
    }


def format_score_report(report):
    """Return a human-readable text representation of a score report."""
    lines = []
    lines.append("=" * 64)
    lines.append("Local Score Report")
    lines.append("=" * 64)
    lines.append(f"User ID   : {report.get('user_id') or '-'}")
    lines.append(f"Name      : {report.get('name') or '-'}")
    lines.append(f"Timestamp : {report['timestamp']}")
    lines.append("-" * 64)
    header = f"{'Module':<28}{'Total':>7}{'Pass':>7}{'Fail':>7}{'Err':>6}{'Skip':>6}{'Score':>9}"
    lines.append(header)
    lines.append("-" * 64)
    for mod in report["modules"]:
        lines.append(
            f"{mod['module']:<28}{mod['total']:>7}{mod['passed']:>7}"
            f"{mod['failed']:>7}{mod['error']:>6}{mod['skipped']:>6}"
            f"{mod['score']:>8.2f}%"
        )
    if not report["modules"]:
        lines.append("No tests were discovered.")
    lines.append("-" * 64)
    lines.append(
        f"Total: {report['total_passed']}/{report['total_tests']} passed"
        f"  ->  Total score: {report['total_score']:.2f} / 100"
    )
    lines.append("=" * 64)
    return "\n".join(lines)


def save_report(report, output_path=None):
    """Archive the report as JSON. Returns the path written."""
    if output_path is None:
        safe_id = str(report.get("user_id") or "anonymous").replace(os.sep, "_")
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        output_path = os.path.join(REPORTS_DIR, f"score_{safe_id}_{stamp}.json")
    directory = os.path.dirname(os.path.abspath(output_path))
    os.makedirs(directory, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2, ensure_ascii=False)
    return output_path


def run_scoring(user_id=None, name=None, output_path=None, tests_dir=TESTS_DIR):
    """Build, print, and archive the score report. Returns the report dict."""
    report = build_score_report(user_id=user_id, name=name, tests_dir=tests_dir)
    print(format_score_report(report))
    path = save_report(report, output_path)
    print(f"Report saved to: {path}")
    return report
