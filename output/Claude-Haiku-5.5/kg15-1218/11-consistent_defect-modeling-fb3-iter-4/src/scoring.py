"""Local scoring script.

Discovers unit tests in the tests/ directory, runs them, computes per-module
pass rates and scores, and builds a ScoreReport aggregating those scores.
"""

import io
import json
import os
import sys
import time
import traceback
import unittest
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Dict, List, Optional

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")

if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)


@dataclass
class TestResult:
    """Outcome of a single unit test."""

    test_id: str
    module_name: str
    passed: bool
    execution_time: float
    error_message: str = ""


@dataclass
class ModuleScore:
    """Pass rate and score of one functional module."""

    module_name: str
    total_tests: int
    passed_tests: int
    pass_rate: float  # fraction in [0, 1]
    score: float  # percentage in [0, 100]


@dataclass
class ScoreReport:
    """Aggregated score report."""

    total_score: float
    generated_at: datetime
    module_scores: List[ModuleScore] = field(default_factory=list)
    test_results: List[TestResult] = field(default_factory=list)
    employee_id: str = ""
    name: str = ""

    def to_dict(self) -> Dict:
        return {
            "employee_id": self.employee_id,
            "name": self.name,
            "total_score": self.total_score,
            "generated_at": self.generated_at.isoformat(timespec="seconds"),
            "module_scores": [asdict(m) for m in self.module_scores],
            "test_results": [asdict(t) for t in self.test_results],
        }

    def to_text(self) -> str:
        lines = []
        lines.append("=" * 60)
        lines.append("Score Report")
        lines.append("=" * 60)
        lines.append(f"Generated at : {self.generated_at.isoformat(timespec='seconds')}")
        if self.employee_id or self.name:
            lines.append(f"Employee ID  : {self.employee_id or '-'}")
            lines.append(f"Name         : {self.name or '-'}")
        lines.append("-" * 60)
        lines.append(f"{'Module':<24}{'Passed':>8}{'Total':>8}{'Pass Rate':>12}{'Score':>10}")
        for m in self.module_scores:
            lines.append(
                f"{m.module_name:<24}{m.passed_tests:>8}{m.total_tests:>8}"
                f"{m.pass_rate * 100:>11.2f}%{m.score:>10.2f}"
            )
        lines.append("-" * 60)
        lines.append(f"Total score: {self.total_score:.2f} / 100")
        failed = [t for t in self.test_results if not t.passed]
        if failed:
            lines.append("-" * 60)
            lines.append("Failed / skipped tests:")
            for t in failed:
                lines.append(f"  - {t.test_id}: {t.error_message}")
        lines.append("=" * 60)
        return "\n".join(lines)


class _RecordingResult(unittest.TextTestResult):
    """TextTestResult that records a TestResult per executed test."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.records: List[TestResult] = []
        self._started_at = 0.0

    def startTest(self, test):
        super().startTest(test)
        self._started_at = time.perf_counter()

    def _elapsed(self) -> float:
        return time.perf_counter() - self._started_at

    def _record(self, test, passed: bool, message: str = "") -> None:
        self.records.append(
            TestResult(
                test_id=test.id(),
                module_name=_module_name_of(test),
                passed=passed,
                execution_time=round(self._elapsed(), 6),
                error_message=message,
            )
        )

    @staticmethod
    def _format_error(err) -> str:
        text = "".join(traceback.format_exception(*err)).strip().splitlines()
        return text[-1] if text else "unknown error"

    def addSuccess(self, test):
        super().addSuccess(test)
        self._record(test, True)

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self._record(test, False, self._format_error(err))

    def addError(self, test, err):
        super().addError(test, err)
        self._record(test, False, self._format_error(err))

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self._record(test, False, f"skipped: {reason}")


def _module_name_of(test) -> str:
    """Map a test case to its functional module name (e.g. test_utils -> utils)."""
    module = test.__class__.__module__
    if module == "unittest.loader":
        # Import failure placeholder: the test id ends with the module name.
        module = test.id().split(".")[-1]
    return module.removeprefix("test_")


def _compute_module_scores(records: List[TestResult]) -> List[ModuleScore]:
    grouped: Dict[str, List[TestResult]] = {}
    for record in records:
        grouped.setdefault(record.module_name, []).append(record)

    scores = []
    for module_name in sorted(grouped):
        items = grouped[module_name]
        total = len(items)
        passed = sum(1 for r in items if r.passed)
        rate = passed / total if total else 0.0
        scores.append(
            ModuleScore(
                module_name=module_name,
                total_tests=total,
                passed_tests=passed,
                pass_rate=round(rate, 4),
                score=round(rate * 100.0, 2),
            )
        )
    return scores


class ScoringScript:
    """Runs the unit tests and generates a ScoreReport."""

    def __init__(
        self,
        tests_dir: str = DEFAULT_TESTS_DIR,
        version: str = "1.0.0",
        script_path: Optional[str] = None,
    ):
        self.tests_dir = os.path.abspath(tests_dir)
        self.version = version
        self.script_path = script_path or os.path.abspath(__file__)

    def discover(self) -> unittest.TestSuite:
        if not os.path.isdir(self.tests_dir):
            raise FileNotFoundError(f"tests directory not found: {self.tests_dir}")
        loader = unittest.TestLoader()
        return loader.discover(
            start_dir=self.tests_dir,
            pattern="test_*.py",
            top_level_dir=self.tests_dir,
        )

    def run(self, employee_id: str = "", name: str = "") -> ScoreReport:
        suite = self.discover()
        runner = unittest.TextTestRunner(
            stream=io.StringIO(),
            resultclass=_RecordingResult,
            verbosity=0,
        )
        result = runner.run(suite)
        records = list(result.records)

        module_scores = _compute_module_scores(records)
        if module_scores:
            total = sum(m.score for m in module_scores) / len(module_scores)
        else:
            total = 0.0

        return ScoreReport(
            total_score=round(total, 2),
            generated_at=datetime.now(),
            module_scores=module_scores,
            test_results=records,
            employee_id=employee_id,
            name=name,
        )


def main() -> int:
    """Standalone entry point for the scoring script."""
    report = ScoringScript().run()
    print(report.to_text())
    return 0 if report.total_score == 100.0 else 1


if __name__ == "__main__":
    sys.exit(main())
