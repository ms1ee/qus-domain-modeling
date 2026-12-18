"""Local scoring script.

Runs the unit tests stored in ``tests/``, groups the outcomes by test module,
computes pass rates and scores, and produces a score report that can be
printed or saved as JSON.
"""

from __future__ import annotations

import datetime as dt
import io
import json
import os
import sys
import traceback
import unittest
import uuid
from dataclasses import asdict, dataclass, field
from typing import Any, List, Optional

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")
MAX_SCORE = 100.0


@dataclass
class TestCaseResult:
    """Outcome of a single test case."""

    test_id: str
    module: str
    passed: bool
    message: str = ""


@dataclass
class ModuleScore:
    """Pass statistics and score of one test module (functional module)."""

    module: str
    total: int
    passed: int
    pass_rate: float
    score: float


@dataclass
class ScoreReport:
    """Complete score report for one submission."""

    submission_id: str
    employee_id: str
    name: str
    generated_at: str
    module_scores: List[ModuleScore] = field(default_factory=list)
    total_score: float = 0.0
    tests_run: int = 0
    tests_passed: int = 0
    results: List[TestCaseResult] = field(default_factory=list)


class RecordingTestResult(unittest.TextTestResult):
    """TextTestResult that additionally records the outcome of every test."""

    def __init__(self, stream, descriptions, verbosity):
        super().__init__(stream, descriptions, verbosity)
        self.outcomes: dict = {}

    @staticmethod
    def _short_error(err) -> str:
        try:
            lines = traceback.format_exception_only(err[0], err[1])
            return lines[-1].strip() if lines else ""
        except Exception:
            return ""

    def _record(self, test, passed: bool, message: str = "") -> None:
        base = getattr(test, "test_case", test)
        key = base.id()
        module = type(base).__module__
        existing = self.outcomes.get(key)
        # A recorded failure is never overwritten by a later success.
        if passed and existing is not None and not existing.passed:
            return
        self.outcomes[key] = TestCaseResult(
            test_id=key, module=module, passed=passed, message=message
        )

    def addSuccess(self, test):
        super().addSuccess(test)
        self._record(test, True)

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self._record(test, False, self._short_error(err))

    def addError(self, test, err):
        super().addError(test, err)
        self._record(test, False, self._short_error(err))

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self._record(test, False, f"skipped: {reason}")

    def addExpectedFailure(self, test, err):
        super().addExpectedFailure(test, err)
        self._record(test, True, "expected failure")

    def addUnexpectedSuccess(self, test):
        super().addUnexpectedSuccess(test)
        self._record(test, False, "unexpected success")

    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, err)
        if err is not None:
            self._record(test, False, self._short_error(err))


def run_test_suite(
    tests_dir: str = TESTS_DIR,
    project_root: str = PROJECT_ROOT,
    stream: Optional[Any] = None,
    verbosity: int = 1,
) -> RecordingTestResult:
    """Discover and run all tests in ``tests_dir`` and return the result object."""
    if project_root not in sys.path:
        sys.path.insert(0, project_root)

    if os.path.isdir(tests_dir):
        suite = unittest.TestLoader().discover(
            start_dir=tests_dir, pattern="test*.py", top_level_dir=tests_dir
        )
    else:
        suite = unittest.TestSuite()

    runner = unittest.TextTestRunner(
        stream=stream if stream is not None else io.StringIO(),
        resultclass=RecordingTestResult,
        verbosity=verbosity,
    )
    return runner.run(suite)


def collect_outcomes(result: RecordingTestResult) -> List[TestCaseResult]:
    """Return the recorded test outcomes sorted by test id."""
    return [result.outcomes[key] for key in sorted(result.outcomes)]


def build_module_scores(outcomes: List[TestCaseResult]) -> List[ModuleScore]:
    """Group outcomes by module and compute pass rates and scores (0-100)."""
    grouped: dict = {}
    for outcome in outcomes:
        grouped.setdefault(outcome.module, []).append(outcome)

    scores: List[ModuleScore] = []
    for module in sorted(grouped):
        items = grouped[module]
        total = len(items)
        passed = sum(1 for item in items if item.passed)
        rate = passed / total if total else 0.0
        scores.append(
            ModuleScore(
                module=module,
                total=total,
                passed=passed,
                pass_rate=round(rate, 4),
                score=round(rate * MAX_SCORE, 2),
            )
        )
    return scores


def compute_total_score(module_scores: List[ModuleScore]) -> float:
    """Total score is the mean of all module scores (0 when there are none)."""
    if not module_scores:
        return 0.0
    return round(sum(m.score for m in module_scores) / len(module_scores), 2)


def generate_score_report(
    employee_id: Optional[str] = None,
    name: Optional[str] = None,
    tests_dir: str = TESTS_DIR,
    stream: Optional[Any] = None,
    verbosity: int = 0,
) -> ScoreReport:
    """Run the tests and build a ScoreReport with identity information."""
    result = run_test_suite(tests_dir=tests_dir, stream=stream, verbosity=verbosity)
    outcomes = collect_outcomes(result)
    module_scores = build_module_scores(outcomes)
    tests_passed = sum(1 for item in outcomes if item.passed)
    return ScoreReport(
        submission_id=uuid.uuid4().hex,
        employee_id=employee_id or "anonymous",
        name=name or "anonymous",
        generated_at=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        module_scores=module_scores,
        total_score=compute_total_score(module_scores),
        tests_run=len(outcomes),
        tests_passed=tests_passed,
        results=outcomes,
    )


def format_report(report: ScoreReport) -> str:
    """Render a score report as human-readable text."""
    lines = [
        "=" * 64,
        "Score Report",
        "=" * 64,
        f"Submission ID : {report.submission_id}",
        f"Employee ID   : {report.employee_id}",
        f"Name          : {report.name}",
        f"Generated at  : {report.generated_at}",
        "",
        f"{'Module':<28}{'Tests':>8}{'Passed':>8}{'Pass Rate':>12}{'Score':>10}",
        "-" * 66,
    ]
    if not report.module_scores:
        lines.append("(no tests discovered)")
    for m in report.module_scores:
        lines.append(
            f"{m.module:<28}{m.total:>8}{m.passed:>8}"
            f"{m.pass_rate * 100:>11.2f}%{m.score:>10.2f}"
        )
    failed = [r for r in report.results if not r.passed]
    if failed:
        lines.append("")
        lines.append("Failed / skipped tests:")
        for item in failed:
            detail = f" - {item.message}" if item.message else ""
            lines.append(f"  [FAIL] {item.test_id}{detail}")
    lines.extend(
        [
            "",
            f"Tests passed  : {report.tests_passed} / {report.tests_run}",
            f"Total score   : {report.total_score:.2f} / {MAX_SCORE:.0f}",
            "=" * 64,
        ]
    )
    return "\n".join(lines)


def save_report(report: ScoreReport, path: str) -> None:
    """Save the score report as JSON at ``path``."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(asdict(report), handle, indent=2, ensure_ascii=False)


@dataclass
class ScoringScript:
    """Scoring script entry object: runs the tests and produces reports."""

    name: str = "local_scoring"
    output_format: str = "text+json"

    def run(
        self,
        employee_id: Optional[str] = None,
        name: Optional[str] = None,
        tests_dir: str = TESTS_DIR,
    ) -> ScoreReport:
        return generate_score_report(
            employee_id=employee_id, name=name, tests_dir=tests_dir
        )
