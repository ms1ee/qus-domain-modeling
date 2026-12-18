"""Local scoring: runs the unit test suite and computes per-module pass rates and scores.

Scoring rules:
- Each test module (``tests/test_<module>.py``) is one scored module.
- A module's pass rate is passed tests / executed tests (skipped tests are ignored).
- A module's score is its pass rate multiplied by 100.
- The total score is the mean of all module scores (0.0 if no tests ran).
"""

import datetime as _dt
import sys
import unittest
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_TESTS_DIR = PROJECT_ROOT / "tests"


@dataclass
class ModuleScore:
    module: str
    total: int
    passed: int
    passRate: float
    score: float


@dataclass
class ScoreReport:
    reportId: str
    totalScore: float
    generatedAt: str
    modules: List[ModuleScore] = field(default_factory=list)
    failures: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def _format_exc(err) -> str:
    exc_type, exc_value = err[0], err[1]
    return f"{getattr(exc_type, '__name__', exc_type)}: {exc_value}"


class OutcomeRecorder(unittest.TestResult):
    """TestResult that records a pass/fail outcome per test case id."""

    def __init__(self) -> None:
        super().__init__()
        self.outcomes: Dict[str, bool] = {}
        self.modules: Dict[str, str] = {}
        self.messages: Dict[str, str] = {}

    @staticmethod
    def _unwrap(test):
        # Sub-tests are wrapped in _SubTest objects that reference the real case.
        return getattr(test, "test_case", test)

    def _record(self, test, passed: bool, message: str = "") -> None:
        case = self._unwrap(test)
        test_id = case.id()
        self.modules.setdefault(test_id, type(case).__module__.split(".")[-1])
        if passed:
            # A failed sub-test must not be overwritten by a later success.
            self.outcomes.setdefault(test_id, True)
        else:
            self.outcomes[test_id] = False
            if message:
                self.messages.setdefault(test_id, message)

    def addSuccess(self, test):
        super().addSuccess(test)
        self._record(test, True)

    def addExpectedFailure(self, test, err):
        super().addExpectedFailure(test, err)
        self._record(test, True)

    def addUnexpectedSuccess(self, test):
        super().addUnexpectedSuccess(test)
        self._record(test, False, "unexpected success")

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self._record(test, False, _format_exc(err))

    def addError(self, test, err):
        super().addError(test, err)
        self._record(test, False, _format_exc(err))

    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, err)
        if err is not None:
            self._record(subtest, False, _format_exc(err))


def _prepare_sys_path(tests_path: Path) -> None:
    for entry in (str(PROJECT_ROOT), str(tests_path)):
        if entry not in sys.path:
            sys.path.insert(0, entry)


def discover_suite(tests_dir=DEFAULT_TESTS_DIR) -> unittest.TestSuite:
    """Discover ``test_*.py`` files under ``tests_dir``.

    Returns an empty suite if the directory does not exist.
    """
    tests_path = Path(tests_dir)
    if not tests_path.is_dir():
        return unittest.TestSuite()
    _prepare_sys_path(tests_path)
    return unittest.TestLoader().discover(
        start_dir=str(tests_path),
        pattern="test_*.py",
        top_level_dir=str(tests_path),
    )


def run_suite(tests_dir=DEFAULT_TESTS_DIR) -> OutcomeRecorder:
    """Run the discovered suite silently and return the recorded outcomes."""
    recorder = OutcomeRecorder()
    discover_suite(tests_dir).run(recorder)
    return recorder


def build_report(recorder: OutcomeRecorder) -> ScoreReport:
    """Convert recorded outcomes into a ScoreReport."""
    grouped: Dict[str, List[bool]] = {}
    for test_id in sorted(recorder.outcomes):
        module = recorder.modules.get(test_id, "unknown")
        grouped.setdefault(module, []).append(recorder.outcomes[test_id])

    modules: List[ModuleScore] = []
    for name in sorted(grouped):
        results = grouped[name]
        total = len(results)
        passed = sum(1 for ok in results if ok)
        rate = passed / total if total else 0.0
        modules.append(
            ModuleScore(
                module=name,
                total=total,
                passed=passed,
                passRate=round(rate, 4),
                score=round(rate * 100, 2),
            )
        )

    total_score = (
        round(sum(m.score for m in modules) / len(modules), 2) if modules else 0.0
    )
    failures = [
        f"{test_id}: {recorder.messages.get(test_id, 'failed')}"
        for test_id in sorted(recorder.outcomes)
        if not recorder.outcomes[test_id]
    ]
    return ScoreReport(
        reportId=str(uuid.uuid4()),
        totalScore=total_score,
        generatedAt=_dt.datetime.now().isoformat(timespec="seconds"),
        modules=modules,
        failures=failures,
    )


def generate_report(tests_dir=DEFAULT_TESTS_DIR) -> ScoreReport:
    """Run the test suite and return the resulting ScoreReport."""
    return build_report(run_suite(tests_dir))


def format_report(report: ScoreReport) -> str:
    """Render a ScoreReport as human-readable text."""
    lines = [
        "=" * 60,
        "Score Report",
        f"Report ID   : {report.reportId}",
        f"Generated at: {report.generatedAt}",
        "-" * 60,
        f"{'Module':<30}{'Passed':>10}{'Total':>10}{'Pass %':>10}",
    ]
    if not report.modules:
        lines.append("(no tests were executed)")
    for module in report.modules:
        lines.append(
            f"{module.module:<30}{module.passed:>10}{module.total:>10}"
            f"{module.passRate * 100:>9.2f}%"
        )
    lines.append("-" * 60)
    lines.append(f"Module scores (each out of 100) are averaged into the total.")
    lines.append(f"TOTAL SCORE : {report.totalScore:.2f} / 100")
    if report.failures:
        lines.append("-" * 60)
        lines.append("Failures:")
        lines.extend(f"  - {failure}" for failure in report.failures)
    lines.append("=" * 60)
    return "\n".join(lines)
