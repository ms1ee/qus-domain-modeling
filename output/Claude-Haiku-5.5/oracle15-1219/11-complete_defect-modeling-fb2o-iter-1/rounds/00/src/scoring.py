"""Local scoring: runs the unit tests in tests/, maps results to processing
functions, computes pass rates and scores, and renders score reports.
"""

from __future__ import annotations

import json
import os
import sys
import time
import traceback
import unittest
from datetime import datetime
from typing import Optional

from models import (
    PLATFORM_NAME,
    PLATFORM_VERSION,
    TOTAL_SCORE,
    DataProcessingModule,
    ModuleScore,
    ProcessingFunction,
    ScoreReport,
    TestResult,
    UserIdentity,
)

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")

DATA_PROCESSING_MODULE = DataProcessingModule(
    name="utils",
    description="Data processing utilities: comparison, filtering, adder generation, "
    "unique extraction, recursive replacement and batch mapping.",
)

PROCESSING_FUNCTIONS = (
    ProcessingFunction("compare_numbers", "Universal numeric comparison (-1/0/1)", "Comparison"),
    ProcessingFunction("filter_data", "Filter a data list with a custom condition", "Filtering"),
    ProcessingFunction("create_adder", "Dynamically generate addition functions", "Generation"),
    ProcessingFunction("extract_unique", "Order-preserving unique extraction", "Deduplication"),
    ProcessingFunction("recursive_replace", "Recursive replacement in nested data", "Transformation"),
    ProcessingFunction("batch_map_replace", "Batch mapping and replacement", "Transformation"),
)


class _RecordingResult(unittest.TestResult):
    """unittest result object that records a TestResult per executed test."""

    def __init__(self) -> None:
        super().__init__()
        self.records: list[TestResult] = []
        self._started_at: Optional[float] = None

    def startTest(self, test) -> None:  # noqa: N802 (unittest API)
        super().startTest(test)
        self._started_at = time.perf_counter()

    def _duration_ms(self) -> int:
        if self._started_at is None:
            return 0
        return int(round((time.perf_counter() - self._started_at) * 1000))

    @staticmethod
    def _format_exc(err) -> str:
        if err is None:
            return ""
        return "".join(traceback.format_exception_only(err[0], err[1])).strip()

    def _record(self, test, status: str, message: str = "") -> None:
        name = getattr(test, "_testMethodName", None) or test.id().split(".")[-1]
        self.records.append(
            TestResult(
                test_id=test.id(),
                name=name,
                status=status,
                duration_ms=self._duration_ms(),
                error_message=message,
            )
        )

    def addSuccess(self, test) -> None:  # noqa: N802
        super().addSuccess(test)
        self._record(test, "passed")

    def addFailure(self, test, err) -> None:  # noqa: N802
        super().addFailure(test, err)
        self._record(test, "failed", self._format_exc(err))

    def addError(self, test, err) -> None:  # noqa: N802
        super().addError(test, err)
        self._record(test, "error", self._format_exc(err))

    def addSkip(self, test, reason) -> None:  # noqa: N802
        super().addSkip(test, reason)
        self._record(test, "skipped", str(reason))

    def addExpectedFailure(self, test, err) -> None:  # noqa: N802
        super().addExpectedFailure(test, err)
        self._record(test, "passed")

    def addUnexpectedSuccess(self, test) -> None:  # noqa: N802
        super().addUnexpectedSuccess(test)
        self._record(test, "failed", "Unexpected success")


def run_tests(tests_dir: str = TESTS_DIR) -> list[TestResult]:
    """Discover and run all tests (tests/test*.py) and return their results."""
    if not os.path.isdir(tests_dir):
        return []
    if SRC_DIR not in sys.path:
        sys.path.insert(0, SRC_DIR)
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=tests_dir, pattern="test*.py", top_level_dir=tests_dir)
    result = _RecordingResult()
    suite.run(result)
    return result.records


def match_function(test_id: str) -> Optional[str]:
    """Return the processing function name a test belongs to, if any."""
    lowered = test_id.lower()
    for func in PROCESSING_FUNCTIONS:
        if func.name in lowered:
            return func.name
    return None


def compute_module_scores(results: list[TestResult]) -> list[ModuleScore]:
    """Compute a ModuleScore for every processing function.

    Each function receives an equal share of the total score; its score equals
    max_score * pass_rate, where pass_rate = passed tests / total tests mapped to it.
    """
    max_score = TOTAL_SCORE / len(PROCESSING_FUNCTIONS)
    scores: list[ModuleScore] = []
    for func in PROCESSING_FUNCTIONS:
        mapped = [r for r in results if match_function(r.test_id) == func.name]
        total = len(mapped)
        passed = sum(1 for r in mapped if r.status == "passed")
        pass_rate = passed / total if total else 0.0
        scores.append(
            ModuleScore(
                function_name=func.name,
                pass_rate=pass_rate,
                score=round(pass_rate * max_score, 2),
                max_score=round(max_score, 2),
                tests_total=total,
                tests_passed=passed,
            )
        )
    return scores


def evaluate(
    user: Optional[UserIdentity] = None,
    run_id: Optional[str] = None,
    output_format: str = "text",
    tests_dir: str = TESTS_DIR,
) -> tuple[ScoreReport, list[TestResult]]:
    """Run the tests and build the score report. Returns (report, results)."""
    results = run_tests(tests_dir)
    module_scores = compute_module_scores(results)
    total = round(sum(m.score for m in module_scores), 2)
    report = ScoreReport(
        total_score=total,
        generated_at=datetime.now(),
        output_format=output_format,
        module_scores=module_scores,
        user=user,
        run_id=run_id,
    )
    return report, results


def render_text(report: ScoreReport, results: Optional[list[TestResult]] = None) -> str:
    """Render a human-readable score report."""
    sep = "=" * 72
    lines = [sep, " Local Score Report", sep]
    lines.append(f"Platform : {PLATFORM_NAME} v{PLATFORM_VERSION}")
    if report.user is not None:
        lines.append(f"Employee : {report.user.employee_id}")
        lines.append(f"Name     : {report.user.name}")
    if report.run_id:
        lines.append(f"Run ID   : {report.run_id}")
    lines.append(f"Generated: {report.generated_at.isoformat(timespec='seconds')}")
    lines.append("-" * 72)
    lines.append(
        f"{'Function':<22}{'Tests':>7}{'Passed':>8}{'PassRate':>11}{'Score':>11}{'Max':>12}"
    )
    for m in report.module_scores:
        lines.append(
            f"{m.function_name:<22}{m.tests_total:>7}{m.tests_passed:>8}"
            f"{m.pass_rate * 100:>10.2f}%{m.score:>11.2f}{m.max_score:>12.2f}"
        )
    lines.append("-" * 72)
    lines.append(f"Total score: {report.total_score:.2f} / {TOTAL_SCORE:.0f}")

    if results is not None:
        failures = [r for r in results if r.status in ("failed", "error")]
        if results and not failures:
            lines.append("All executed tests passed.")
        if failures:
            lines.append("")
            lines.append(f"Failed/error tests ({len(failures)}):")
            for r in failures:
                lines.append(f"  - {r.test_id}")
                if r.error_message:
                    for part in r.error_message.splitlines():
                        lines.append(f"      {part}")
    lines.append(sep)
    return "\n".join(lines)


def render_json(report: ScoreReport) -> str:
    """Render the score report as JSON text."""
    return json.dumps(report.to_dict(), indent=2, ensure_ascii=False)


def render_report(report: ScoreReport, results: Optional[list[TestResult]] = None) -> str:
    """Render the report according to report.output_format ('text' or 'json')."""
    if report.output_format == "json":
        return render_json(report)
    return render_text(report, results)
