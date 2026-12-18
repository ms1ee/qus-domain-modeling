"""Automated test execution and local score feedback."""

from __future__ import annotations

import json
import re
import sys
import traceback
import unittest
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

SRC_DIR = Path(__file__).resolve().parent
ROOT_DIR = SRC_DIR.parent
TESTS_DIR = ROOT_DIR / "tests"
REPORTS_DIR = ROOT_DIR / "reports"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from models import ModuleScore, ScoreReport, Submission, Submitter, TestResult  # noqa: E402


@dataclass
class TestOutcome:
    test_id: str
    module_name: str
    result: TestResult


def _format_error(err: Tuple) -> str:
    exc_type, exc_value, _ = err
    text = "".join(traceback.format_exception_only(exc_type, exc_value)).strip()
    return text


class _RecordingResult(unittest.TestResult):
    """TestResult that records a TestResult model per test id."""

    def __init__(self) -> None:
        super().__init__()
        self.outcomes: Dict[str, TestResult] = {}

    def _record(self, test, passed: bool, message: str = "") -> None:
        self.outcomes[test.id()] = TestResult(
            passed=passed, executed_at=datetime.now(), error_message=message
        )

    def addSuccess(self, test) -> None:
        super().addSuccess(test)
        self._record(test, True)

    def addFailure(self, test, err) -> None:
        super().addFailure(test, err)
        self._record(test, False, _format_error(err))

    def addError(self, test, err) -> None:
        super().addError(test, err)
        self._record(test, False, _format_error(err))

    def addSkip(self, test, reason) -> None:
        super().addSkip(test, reason)
        self._record(test, False, f"skipped: {reason}")


def _flatten(suite) -> List:
    tests = []
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            tests.extend(_flatten(item))
        else:
            tests.append(item)
    return tests


def discover_suite(tests_dir: Path) -> unittest.TestSuite:
    """Discover unit tests in tests_dir (pattern test*.py)."""
    if not tests_dir.is_dir():
        return unittest.TestSuite()
    loader = unittest.TestLoader()
    return loader.discover(
        start_dir=str(tests_dir),
        pattern="test*.py",
        top_level_dir=str(tests_dir),
    )


def module_name_for(test) -> str:
    """Map a test case to a module name, e.g. TestCompareNumbers -> compare_numbers."""
    name = type(test).__name__
    if name.startswith("Test"):
        name = name[4:]
    name = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", name).lower()
    return name or "general"


def run_tests(tests_dir: Path = TESTS_DIR) -> List[TestOutcome]:
    """Run all discovered tests silently and return per-test outcomes."""
    suite = discover_suite(tests_dir)
    tests = _flatten(suite)
    result = _RecordingResult()
    suite.run(result)

    now = datetime.now()
    outcomes: List[TestOutcome] = []
    for test in tests:
        test_id = test.id()
        test_result = result.outcomes.get(test_id) or TestResult(
            passed=False, executed_at=now, error_message="not executed"
        )
        outcomes.append(
            TestOutcome(test_id=test_id, module_name=module_name_for(test), result=test_result)
        )
    return outcomes


def run_unit_tests(tests_dir: Path = TESTS_DIR) -> int:
    """Run unit tests with verbose output. Returns 0 on success, 1 otherwise."""
    suite = discover_suite(tests_dir)
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    return 0 if result.wasSuccessful() else 1


def compute_module_scores(outcomes: List[TestOutcome]) -> List[ModuleScore]:
    groups: Dict[str, List[bool]] = {}
    for outcome in outcomes:
        groups.setdefault(outcome.module_name, []).append(outcome.result.passed)

    scores: List[ModuleScore] = []
    for name in sorted(groups):
        results = groups[name]
        rate = sum(1 for passed in results if passed) / len(results)
        scores.append(
            ModuleScore(module_name=name, pass_rate=round(rate, 4), score=round(rate * 100, 2))
        )
    return scores


def build_score_report(tests_dir: Path = TESTS_DIR, submitter: Optional[Submitter] = None) -> ScoreReport:
    outcomes = run_tests(tests_dir)
    module_scores = compute_module_scores(outcomes)
    total = round(sum(m.score for m in module_scores) / len(module_scores), 2) if module_scores else 0.0

    submission = Submission(submission_id=uuid.uuid4().hex, submitted_at=datetime.now())
    return ScoreReport(
        total_score=total,
        generated_at=submission.submitted_at,
        module_scores=module_scores,
        submission_id=submission.submission_id,
        employee_id=submitter.employee_id if submitter else "",
        name=submitter.name if submitter else "",
    )


def format_report(report: ScoreReport) -> str:
    lines = [
        "=" * 60,
        "Local Score Report",
        "=" * 60,
        f"Employee ID : {report.employee_id or '-'}",
        f"Name        : {report.name or '-'}",
        f"Submission  : {report.submission_id}",
        f"Generated   : {report.generated_at.isoformat(timespec='seconds')}",
        "-" * 60,
        f"{'Module':<30}{'Pass Rate':>15}{'Score':>15}",
    ]
    if not report.module_scores:
        lines.append("No tests found.")
    for module in report.module_scores:
        lines.append(
            f"{module.module_name:<30}{module.pass_rate * 100:>14.2f}%{module.score:>15.2f}"
        )
    lines.append("-" * 60)
    lines.append(f"Total Score : {report.total_score:.2f} / 100")
    lines.append("=" * 60)
    return "\n".join(lines)


def write_report(report: ScoreReport, output_dir: Path = REPORTS_DIR) -> Path:
    """Archive the score report as JSON and return its path."""
    output_dir.mkdir(parents=True, exist_ok=True)
    safe_id = re.sub(r"[^A-Za-z0-9_-]+", "_", report.employee_id or "anonymous") or "anonymous"
    stamp = report.generated_at.strftime("%Y%m%d_%H%M%S")
    path = output_dir / f"score_{safe_id}_{stamp}_{report.submission_id[:8]}.json"
    path.write_text(json.dumps(report.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8")
    return path
