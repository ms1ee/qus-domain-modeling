"""Local scoring: runs the unit tests and computes per-module pass rates."""

import datetime as _dt
import os
import sys
import unittest
from dataclasses import dataclass, field

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")
FUNCTIONAL_MODULES = ["utils"]


@dataclass
class TestCaseResult:
    testId: str
    scenarioType: str
    filePath: str
    module: str
    passed: bool
    message: str = ""


@dataclass
class ScoreReport:
    passRatesByModule: dict = field(default_factory=dict)
    totalScore: float = 0.0
    generatedAt: _dt.datetime = field(default_factory=_dt.datetime.now)
    testCount: int = 0
    passedCount: int = 0


def _flatten(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _flatten(item)
        else:
            yield item


def _module_name(test):
    """Map a test case to its functional module name, e.g. test_utils -> utils."""
    last = type(test).__module__.rsplit(".", 1)[-1]
    if last.startswith("test_"):
        return last[len("test_"):]
    return last


def _scenario_type(method_name):
    name = method_name.lower()
    if any(k in name for k in ("error", "invalid", "raise", "abnormal", "bad")):
        return "abnormal"
    if any(k in name for k in ("boundary", "edge", "empty", "limit")):
        return "boundary"
    return "normal"


def _file_path(test):
    module = sys.modules.get(type(test).__module__)
    file_name = getattr(module, "__file__", None)
    if not file_name:
        return "unknown"
    return os.path.relpath(file_name, PROJECT_ROOT)


def run_tests(tests_dir=TESTS_DIR):
    """Discover and run every test case, returning one TestCaseResult per test."""
    if not os.path.isdir(tests_dir):
        return []
    if PROJECT_ROOT not in sys.path:
        sys.path.insert(0, PROJECT_ROOT)

    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=tests_dir, top_level_dir=tests_dir)

    results = []
    for test in _flatten(suite):
        outcome = unittest.TestResult()
        test.run(outcome)
        problems = outcome.failures + outcome.errors
        passed = outcome.wasSuccessful() and not outcome.skipped
        message = ""
        if problems:
            lines = problems[0][1].strip().splitlines()
            message = lines[-1] if lines else ""
        method = getattr(test, "_testMethodName", test.id())
        results.append(TestCaseResult(
            testId=test.id(),
            scenarioType=_scenario_type(method),
            filePath=_file_path(test),
            module=_module_name(test),
            passed=bool(passed),
            message=message,
        ))
    return results


def build_report(results, now=None):
    """Compute pass rates per module (0..1) and a total score (0..100)."""
    modules = list(FUNCTIONAL_MODULES)
    for r in results:
        if r.module not in modules:
            modules.append(r.module)

    rates = {}
    for m in modules:
        group = [r for r in results if r.module == m]
        rates[m] = round(sum(1 for r in group if r.passed) / len(group), 4) if group else 0.0

    total = round(100.0 * sum(rates.values()) / len(rates), 2) if rates else 0.0
    return ScoreReport(
        passRatesByModule=rates,
        totalScore=total,
        generatedAt=now or _dt.datetime.now(),
        testCount=len(results),
        passedCount=sum(1 for r in results if r.passed),
    )


def format_report(report, results):
    """Return a human-readable text report with detailed and total scores."""
    lines = []
    lines.append("=" * 60)
    lines.append("Local Score Report")
    lines.append("Generated at: {}".format(report.generatedAt.isoformat(timespec="seconds")))
    lines.append("=" * 60)
    if not results:
        lines.append("No test cases were found in the tests/ directory.")
    lines.append("")
    lines.append("Module pass rates:")
    for module, rate in report.passRatesByModule.items():
        lines.append("  {:<20} {:6.2f}%".format(module, rate * 100))
    lines.append("")
    lines.append("Test case details:")
    for r in results:
        status = "PASS" if r.passed else "FAIL"
        lines.append("  [{}] {} ({}, {}, {})".format(
            status, r.testId, r.scenarioType, r.module, r.filePath))
        if not r.passed and r.message:
            lines.append("         -> {}".format(r.message))
    lines.append("")
    lines.append("Tests passed: {}/{}".format(report.passedCount, report.testCount))
    lines.append("Total score: {:.2f} / 100".format(report.totalScore))
    lines.append("=" * 60)
    return "\n".join(lines)


def evaluate(tests_dir=TESTS_DIR):
    """Run the tests and build the score report. Returns (results, report)."""
    results = run_tests(tests_dir)
    report = build_report(results)
    return results, report
