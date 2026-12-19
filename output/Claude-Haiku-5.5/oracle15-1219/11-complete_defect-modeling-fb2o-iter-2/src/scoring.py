"""Automated test execution and local score feedback.

Runs the unit tests in the tests/ directory, groups outcomes by functional module
(test_<module>.py -> <module>), computes pass rates and scores, and builds a
ScoringReport.
"""

import os
import sys
import traceback
import unittest
from datetime import datetime, timezone

from .models import ModuleScore, ScoringReport

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(PROJECT_ROOT, "src")
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")


class _RecordingResult(unittest.TestResult):
    """TestResult that records the outcome of every test with its module name."""

    def __init__(self):
        super().__init__()
        self.outcomes = []  # list of (module_name, status, test_id, message)

    @staticmethod
    def _module_name(test):
        full = test.__class__.__module__ or ""
        last = full.split(".")[-1]
        if last.startswith("test_"):
            last = last[len("test_"):]
        return last or "unknown"

    @staticmethod
    def _exc_message(err):
        lines = traceback.format_exception(*err)
        return lines[-1].strip() if lines else ""

    def _record(self, test, status, message=""):
        self.outcomes.append((self._module_name(test), status, test.id(), message))

    def addSuccess(self, test):
        super().addSuccess(test)
        self._record(test, "passed")

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self._record(test, "failed", self._exc_message(err))

    def addError(self, test, err):
        super().addError(test, err)
        self._record(test, "error", self._exc_message(err))

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self._record(test, "skipped", str(reason))

    def addExpectedFailure(self, test, err):
        super().addExpectedFailure(test, err)
        self._record(test, "passed", "expected failure")

    def addUnexpectedSuccess(self, test):
        super().addUnexpectedSuccess(test)
        self._record(test, "failed", "unexpected success")


def _ensure_import_paths():
    for path in (PROJECT_ROOT, SRC_DIR):
        if path not in sys.path:
            sys.path.insert(0, path)


def run_tests(tests_dir=TESTS_DIR, verbosity=0):
    """Discover and run all tests under tests_dir and return the recording result.

    Raises FileNotFoundError if tests_dir does not exist.
    """
    if not os.path.isdir(tests_dir):
        raise FileNotFoundError(f"tests directory not found: {tests_dir}")
    _ensure_import_paths()
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=tests_dir, top_level_dir=tests_dir)
    result = _RecordingResult()
    suite.run(result)
    if verbosity:
        print(
            f"Ran {result.testsRun} tests: "
            f"{len(result.failures)} failure(s), {len(result.errors)} error(s), "
            f"{len(result.skipped)} skipped"
        )
    return result


def build_scoring_report(result, submission=None, output_format="text"):
    """Build a ScoringReport from a recording test result.

    Each module's pass rate is passed / (passed + failed + error); skipped tests are
    excluded. A module's score is pass_rate * 100. The total score is the mean of
    module scores (0.0 when no module has counted tests).
    """
    grouped = {}
    failures = []
    totals = {"passed": 0, "failed": 0, "skipped": 0}

    for module, status, test_id, message in result.outcomes:
        counts = grouped.setdefault(module, {"passed": 0, "failed": 0})
        if status == "passed":
            counts["passed"] += 1
            totals["passed"] += 1
        elif status == "skipped":
            totals["skipped"] += 1
        else:
            counts["failed"] += 1
            totals["failed"] += 1
            failures.append({"module": module, "testId": test_id, "status": status, "message": message})

    module_scores = []
    for name in sorted(grouped):
        counts = grouped[name]
        counted = counts["passed"] + counts["failed"]
        if counted == 0:
            continue
        rate = counts["passed"] / counted
        module_scores.append(ModuleScore(name, round(rate, 4), round(rate * 100, 2)))

    if module_scores:
        total = round(sum(s.score for s in module_scores) / len(module_scores), 2)
    else:
        total = 0.0

    return ScoringReport(
        generated_at=datetime.now(timezone.utc),
        total_score=total,
        output_format=output_format,
        module_scores=module_scores,
        failures=failures,
        submission=submission,
        passed=totals["passed"],
        failed=totals["failed"],
        skipped=totals["skipped"],
    )


def render_text(report, platform_label="Data Processing and Testing Platform"):
    """Render a ScoringReport as human-readable text."""
    lines = [platform_label, ""]
    if report.submission:
        user = report.submission.user
        lines.append(f"Submission ID : {report.submission.submission_id}")
        lines.append(f"Submitted by  : {user.name} ({user.employee_id})")
        lines.append(f"Interface     : {report.submission.interface}")
        lines.append("")
    lines.append(f"{'Module':<24}{'Pass Rate':>12}{'Score':>10}")
    lines.append("-" * 46)
    if not report.module_scores:
        lines.append("(no test results)")
    for s in report.module_scores:
        lines.append(f"{s.module_name:<24}{s.pass_rate * 100:>11.2f}%{s.score:>10.2f}")
    lines.append("-" * 46)
    lines.append(f"Tests passed: {report.passed}, failed: {report.failed}, skipped: {report.skipped}")
    lines.append(f"Total score : {report.total_score:.2f} / 100")
    if report.failures:
        lines.append("")
        lines.append("Failures:")
        for f in report.failures:
            lines.append(f"  [{f['status']}] {f['testId']}")
            if f["message"]:
                lines.append(f"      {f['message']}")
    return "\n".join(lines)
