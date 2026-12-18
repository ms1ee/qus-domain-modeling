"""Local scoring script.

Runs the unit test suite in the tests/ directory, groups results by functional
module (test_<module>.py -> <module>), computes pass rates and scores, and
renders the report as text or JSON.

Scoring rules:
    module score = module pass rate * 100
    total score  = mean of module scores (0-100)
    overall pass rate = passed tests / total tests
"""
from __future__ import annotations

import contextlib
import datetime as dt
import io
import json
import sys
import time
import unittest
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

SCRIPT_NAME = "local-scorer"
SCRIPT_VERSION = "1.0.0"
TEST_MODULE_PREFIX = "test_"
TEST_FILE_PATTERN = "test*.py"
FORMATS = ("text", "json")


@dataclass
class TestResult:
    test_id: str
    module_name: str
    passed: bool
    execution_time_ms: float
    error_message: str
    executed_at: dt.datetime

    def to_dict(self) -> dict:
        return {
            "testCaseId": self.test_id,
            "moduleName": self.module_name,
            "passed": self.passed,
            "executionTimeMs": self.execution_time_ms,
            "errorMessage": self.error_message,
            "executedAt": self.executed_at.isoformat(timespec="seconds"),
        }


@dataclass
class ModuleScore:
    module_name: str
    passed: int
    total: int
    pass_rate: float
    score: float

    def to_dict(self) -> dict:
        return {
            "moduleName": self.module_name,
            "passed": self.passed,
            "total": self.total,
            "passRate": self.pass_rate,
            "score": self.score,
        }


@dataclass
class ScoreReport:
    total_score: float
    overall_pass_rate: float
    generated_at: dt.datetime
    output_format: str = "text"
    module_scores: List[ModuleScore] = field(default_factory=list)
    results: List[TestResult] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "totalScore": self.total_score,
            "overallPassRate": self.overall_pass_rate,
            "generatedAt": self.generated_at.isoformat(timespec="seconds"),
            "outputFormat": self.output_format,
            "moduleScores": [m.to_dict() for m in self.module_scores],
            "results": [r.to_dict() for r in self.results],
        }

    def to_text(self) -> str:
        lines = [
            "Local Score Report",
            f"Generated at: {self.generated_at.isoformat(timespec='seconds')}",
            "",
            f"{'Module':<24}{'Passed':>10}{'Pass Rate':>12}{'Score':>10}",
            "-" * 56,
        ]
        for m in self.module_scores:
            passed_total = f"{m.passed}/{m.total}"
            rate = f"{m.pass_rate * 100:.2f}%"
            lines.append(f"{m.module_name:<24}{passed_total:>10}{rate:>12}{m.score:>10.2f}")
        lines.append("-" * 56)
        lines.append(f"Total score: {self.total_score:.2f} / 100")
        lines.append(f"Overall pass rate: {self.overall_pass_rate * 100:.2f}%")

        failed = [r for r in self.results if not r.passed]
        if failed:
            lines.append("")
            lines.append("Failed or skipped tests:")
            for r in failed:
                lines.append(f"  - {r.test_id}: {r.error_message}")
        return "\n".join(lines)

    def render(self, output_format: str = "text") -> str:
        if output_format == "json":
            return json.dumps(self.to_dict(), indent=2, ensure_ascii=False)
        if output_format == "text":
            return self.to_text()
        raise ValueError(f"unsupported output format: {output_format}")


def _format_exception(err) -> str:
    exc_type, exc_value, _ = err
    return f"{exc_type.__name__}: {exc_value}"


def _module_name(test: unittest.TestCase) -> str:
    if type(test).__name__ == "_FailedTest":
        name = getattr(test, "_testMethodName", "") or "unknown"
    else:
        name = type(test).__module__.rsplit(".", 1)[-1]
    if name.startswith(TEST_MODULE_PREFIX):
        name = name[len(TEST_MODULE_PREFIX):]
    return name or "unknown"


class _RecordingResult(unittest.TestResult):
    """TestResult that records one TestResult entry per executed test."""

    def __init__(self) -> None:
        super().__init__()
        self.records: List[TestResult] = []
        self._failure_messages: Dict[str, str] = {}
        self._start_times: Dict[str, float] = {}

    def startTest(self, test) -> None:
        super().startTest(test)
        self._start_times[test.id()] = time.perf_counter()

    def _mark_failed(self, test, message: str) -> None:
        self._failure_messages.setdefault(test.id(), message)

    def addFailure(self, test, err) -> None:
        super().addFailure(test, err)
        self._mark_failed(test, _format_exception(err))

    def addError(self, test, err) -> None:
        super().addError(test, err)
        self._mark_failed(test, _format_exception(err))

    def addSkip(self, test, reason) -> None:
        super().addSkip(test, reason)
        self._mark_failed(test, f"skipped: {reason}")

    def addUnexpectedSuccess(self, test) -> None:
        super().addUnexpectedSuccess(test)
        self._mark_failed(test, "unexpected success")

    def stopTest(self, test) -> None:
        super().stopTest(test)
        test_id = test.id()
        started = self._start_times.pop(test_id, time.perf_counter())
        elapsed_ms = (time.perf_counter() - started) * 1000.0
        message = self._failure_messages.pop(test_id, "")
        self.records.append(
            TestResult(
                test_id=test_id,
                module_name=_module_name(test),
                passed=not message,
                execution_time_ms=round(elapsed_ms, 3),
                error_message=message,
                executed_at=dt.datetime.now(),
            )
        )


def build_report(records: List[TestResult], output_format: str = "text") -> ScoreReport:
    """Aggregate test records into per-module scores and a total score."""
    groups: Dict[str, List[TestResult]] = {}
    for record in records:
        groups.setdefault(record.module_name, []).append(record)

    module_scores: List[ModuleScore] = []
    for name, recs in groups.items():
        passed = sum(1 for r in recs if r.passed)
        total = len(recs)
        rate = passed / total if total else 0.0
        module_scores.append(
            ModuleScore(
                module_name=name,
                passed=passed,
                total=total,
                pass_rate=round(rate, 4),
                score=round(rate * 100.0, 2),
            )
        )

    if module_scores:
        total_score = round(sum(m.score for m in module_scores) / len(module_scores), 2)
    else:
        total_score = 0.0

    if records:
        overall = sum(1 for r in records if r.passed) / len(records)
    else:
        overall = 0.0

    return ScoreReport(
        total_score=total_score,
        overall_pass_rate=round(overall, 4),
        generated_at=dt.datetime.now(),
        output_format=output_format,
        module_scores=module_scores,
        results=list(records),
    )


class ScoringScript:
    """Local scoring script that runs the test suite and produces a report."""

    def __init__(self, name: str = SCRIPT_NAME, version: str = SCRIPT_VERSION,
                 script_path: Optional[str] = None) -> None:
        self.name = name
        self.version = version
        self.script_path = script_path or str(Path(__file__).resolve())

    def run_tests(self, tests_dir) -> List[TestResult]:
        """Discover and run all unit tests under ``tests_dir``; return records."""
        tests_path = Path(tests_dir).resolve()
        if not tests_path.is_dir():
            raise FileNotFoundError(f"tests directory not found: {tests_path}")
        suite = unittest.TestLoader().discover(
            start_dir=str(tests_path),
            pattern=TEST_FILE_PATTERN,
            top_level_dir=str(tests_path),
        )
        recorder = _RecordingResult()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            suite.run(recorder)
        return recorder.records

    def evaluate(self, tests_dir, output_format: str = "text") -> ScoreReport:
        """Run the tests and return the aggregated score report."""
        if output_format not in FORMATS:
            raise ValueError(f"unsupported output format: {output_format}")
        records = self.run_tests(tests_dir)
        return build_report(records, output_format)
