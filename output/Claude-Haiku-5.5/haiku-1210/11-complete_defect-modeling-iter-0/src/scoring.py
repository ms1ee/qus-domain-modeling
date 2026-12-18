"""Automated unit test execution, module pass-rate statistics and scoring."""

from __future__ import annotations

import contextlib
import io
import json
import sys
import traceback
import unittest
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_TESTS_DIR = PROJECT_ROOT / "tests"

_ABNORMAL_KEYWORDS = ("abnormal", "invalid", "error", "exception", "raise", "fail")
_BOUNDARY_KEYWORDS = ("boundary", "edge", "limit", "empty", "zero", "max", "min")


@dataclass
class Submission:
    """Identity of the person submitting the run."""

    employee_id: str
    user_name: str
    submitted_at: datetime = field(default_factory=datetime.now)


@dataclass
class UnitTestResult:
    """Outcome of a single unit test (UnitTest entity)."""

    test_id: str
    name: str
    module: str
    scenario_type: str
    passed: bool
    message: str = ""


@dataclass
class ModuleScore:
    """Pass rate and score of one functional module."""

    module_name: str
    total_tests: int
    passed_tests: int
    pass_rate: float
    score: float


@dataclass
class ScoreReport:
    """Aggregated score report (ScoreReport entity)."""

    total_score: float
    generated_at: datetime
    module_scores: list[ModuleScore]
    test_results: list[UnitTestResult]
    submission: Optional[Submission] = None


class _RecordingResult(unittest.TestResult):
    """TestResult that remembers the outcome of every top-level test."""

    def __init__(self) -> None:
        super().__init__()
        self._records: dict = {}
        self._order: list = []

    def _record(self, test, passed: bool, message: str) -> None:
        key = test.id()
        if key not in self._records:
            self._order.append(key)
        self._records[key] = (test, passed, message)

    @staticmethod
    def _format(err) -> str:
        text = "".join(traceback.format_exception(*err)).strip()
        return text[-500:]

    def addSuccess(self, test) -> None:
        super().addSuccess(test)
        self._record(test, True, "")

    def addFailure(self, test, err) -> None:
        super().addFailure(test, err)
        self._record(test, False, self._format(err))

    def addError(self, test, err) -> None:
        super().addError(test, err)
        self._record(test, False, self._format(err))

    def addSkip(self, test, reason) -> None:
        super().addSkip(test, reason)
        self._record(test, False, f"skipped: {reason}")

    def addExpectedFailure(self, test, err) -> None:
        super().addExpectedFailure(test, err)
        self._record(test, True, "expected failure")

    def addUnexpectedSuccess(self, test) -> None:
        super().addUnexpectedSuccess(test)
        self._record(test, False, "unexpected success")


def classify_scenario(test_name: str) -> str:
    """Classify a test as 'normal', 'abnormal' or 'boundary' from its name."""
    lowered = test_name.lower()
    if any(keyword in lowered for keyword in _ABNORMAL_KEYWORDS):
        return "abnormal"
    if any(keyword in lowered for keyword in _BOUNDARY_KEYWORDS):
        return "boundary"
    return "normal"


def _module_of(test) -> str:
    module = test.__class__.__module__.rsplit(".", 1)[-1]
    if module.startswith("test_"):
        module = module[len("test_"):]
    return module or "unknown"


def run_unit_tests(
    tests_dir: Path | str = DEFAULT_TESTS_DIR,
    project_root: Path | str = PROJECT_ROOT,
) -> list[UnitTestResult]:
    """Discover and run all ``test_*.py`` files in ``tests_dir``.

    Returns one UnitTestResult per executed test, in execution order.
    Returns an empty list if the directory does not exist.
    """
    tests_path = Path(tests_dir)
    if not tests_path.is_dir():
        return []

    root_str = str(project_root)
    if root_str not in sys.path:
        sys.path.insert(0, root_str)
    tests_str = str(tests_path)
    if tests_str not in sys.path:
        sys.path.insert(0, tests_str)

    loader = unittest.TestLoader()
    suite = loader.discover(
        start_dir=tests_str,
        pattern="test_*.py",
        top_level_dir=tests_str,
    )

    result = _RecordingResult()
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        suite.run(result)

    results: list[UnitTestResult] = []
    for key in result._order:
        test, passed, message = result._records[key]
        name = getattr(test, "_testMethodName", key)
        results.append(
            UnitTestResult(
                test_id=key,
                name=name,
                module=_module_of(test),
                scenario_type=classify_scenario(name),
                passed=passed,
                message=message,
            )
        )
    return results


def compute_module_scores(results: list[UnitTestResult]) -> list[ModuleScore]:
    """Compute pass rate and score (0-100) for each module."""
    grouped: dict[str, list[UnitTestResult]] = {}
    for item in results:
        grouped.setdefault(item.module, []).append(item)

    scores: list[ModuleScore] = []
    for module_name, items in grouped.items():
        total = len(items)
        passed = sum(1 for item in items if item.passed)
        pass_rate = passed / total if total else 0.0
        scores.append(
            ModuleScore(
                module_name=module_name,
                total_tests=total,
                passed_tests=passed,
                pass_rate=round(pass_rate, 4),
                score=round(pass_rate * 100.0, 2),
            )
        )
    return scores


def compute_total_score(module_scores: list[ModuleScore]) -> float:
    """Average of module scores (each module weighted equally)."""
    if not module_scores:
        return 0.0
    return round(sum(m.score for m in module_scores) / len(module_scores), 2)


def build_report(
    submission: Optional[Submission] = None,
    tests_dir: Path | str = DEFAULT_TESTS_DIR,
    project_root: Path | str = PROJECT_ROOT,
) -> ScoreReport:
    """Run the tests and build a complete score report."""
    results = run_unit_tests(tests_dir, project_root)
    module_scores = compute_module_scores(results)
    return ScoreReport(
        total_score=compute_total_score(module_scores),
        generated_at=datetime.now(),
        module_scores=module_scores,
        test_results=results,
        submission=submission,
    )


def format_report(report: ScoreReport) -> str:
    """Render a human-readable text report."""
    lines = ["=" * 60, "Score Report", "=" * 60]
    if report.submission is not None:
        lines.append(f"Employee ID : {report.submission.employee_id}")
        lines.append(f"Name        : {report.submission.user_name}")
        lines.append(f"Submitted at: {report.submission.submitted_at.isoformat(timespec='seconds')}")
    lines.append(f"Generated at: {report.generated_at.isoformat(timespec='seconds')}")
    lines.append("-" * 60)

    if not report.module_scores:
        lines.append("No unit tests found.")
    else:
        lines.append(f"{'Module':<20}{'Passed':>10}{'Total':>10}{'Pass Rate':>12}{'Score':>10}")
        for m in report.module_scores:
            lines.append(
                f"{m.module_name:<20}{m.passed_tests:>10}{m.total_tests:>10}"
                f"{m.pass_rate * 100:>11.2f}%{m.score:>10.2f}"
            )

    failed = [t for t in report.test_results if not t.passed]
    if failed:
        lines.append("-" * 60)
        lines.append("Failed tests:")
        for t in failed:
            lines.append(f"  [{t.scenario_type}] {t.test_id}")

    lines.append("-" * 60)
    lines.append(f"Total score: {report.total_score:.2f} / 100")
    lines.append("=" * 60)
    return "\n".join(lines)


def report_to_dict(report: ScoreReport) -> dict:
    """Convert a report into JSON-serializable data."""
    return {
        "total_score": report.total_score,
        "generated_at": report.generated_at.isoformat(timespec="seconds"),
        "submission": (
            {
                "employee_id": report.submission.employee_id,
                "user_name": report.submission.user_name,
                "submitted_at": report.submission.submitted_at.isoformat(timespec="seconds"),
            }
            if report.submission is not None
            else None
        ),
        "module_scores": [
            {
                "module_name": m.module_name,
                "total_tests": m.total_tests,
                "passed_tests": m.passed_tests,
                "pass_rate": m.pass_rate,
                "score": m.score,
            }
            for m in report.module_scores
        ],
        "test_results": [
            {
                "test_id": t.test_id,
                "name": t.name,
                "module": t.module,
                "scenario_type": t.scenario_type,
                "passed": t.passed,
                "message": t.message,
            }
            for t in report.test_results
        ],
    }


def save_report_json(report: ScoreReport, path: Path | str) -> Path:
    """Write the report as JSON and return the written path."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report_to_dict(report), indent=2, ensure_ascii=False), encoding="utf-8")
    return target
