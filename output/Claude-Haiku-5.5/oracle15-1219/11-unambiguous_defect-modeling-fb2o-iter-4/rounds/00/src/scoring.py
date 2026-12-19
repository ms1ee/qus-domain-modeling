"""Local test execution, module scoring and score report generation."""

import json
import os
import sys
import time
import unittest
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import List, Optional

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(PROJECT_ROOT, "src")
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")


@dataclass
class TestResult:
    test_id: str
    module_name: str
    passed: bool
    duration_ms: int
    error_message: str
    executed_at: str


@dataclass
class ModuleScore:
    module_name: str
    total: int
    passed: int
    pass_rate: float
    score: float


@dataclass
class ScoreReport:
    total_score: float
    generated_at: str
    output_format: str
    modules: List[ModuleScore] = field(default_factory=list)
    results: List[TestResult] = field(default_factory=list)
    submission_id: Optional[str] = None
    user_id: Optional[str] = None
    user_name: Optional[str] = None


class _RecordingResult(unittest.TestResult):
    """TestResult that records per-test pass/fail, duration and error text."""

    def __init__(self):
        super().__init__()
        self.failure_messages = {}
        self.records = []
        self._started = 0.0
        self._executed_at = ""

    def startTest(self, test):
        super().startTest(test)
        self._started = time.perf_counter()
        self._executed_at = datetime.now(timezone.utc).isoformat()

    def _mark_failed(self, test, message):
        self.failure_messages.setdefault(test.id(), message)

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self._mark_failed(test, self._exc_info_to_string(err, test))

    def addError(self, test, err):
        super().addError(test, err)
        self._mark_failed(test, self._exc_info_to_string(err, test))

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self._mark_failed(test, f"skipped: {reason}")

    def addUnexpectedSuccess(self, test):
        super().addUnexpectedSuccess(test)
        self._mark_failed(test, "unexpected success")

    def stopTest(self, test):
        super().stopTest(test)
        duration = int(round((time.perf_counter() - self._started) * 1000))
        test_id = test.id()
        failed = test_id in self.failure_messages
        module_name = test.__class__.__module__.split(".")[-1]
        self.records.append(
            TestResult(
                test_id=test_id,
                module_name=module_name,
                passed=not failed,
                duration_ms=duration,
                error_message=self.failure_messages.get(test_id, ""),
                executed_at=self._executed_at,
            )
        )


def _ensure_paths():
    for path in (SRC_DIR, PROJECT_ROOT, TESTS_DIR):
        if path not in sys.path:
            sys.path.insert(0, path)


def run_tests(tests_dir=TESTS_DIR):
    """Discover and run all unit tests in ``tests_dir`` and return TestResult records."""
    if not os.path.isdir(tests_dir):
        return []
    _ensure_paths()
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=tests_dir, pattern="test*.py", top_level_dir=tests_dir)
    result = _RecordingResult()
    suite.run(result)
    return result.records


def compute_module_scores(results):
    """Group test results by module and compute pass rate and score (0-100)."""
    grouped = {}
    for record in results:
        grouped.setdefault(record.module_name, []).append(record)
    scores = []
    for module_name, records in grouped.items():
        total = len(records)
        passed = sum(1 for r in records if r.passed)
        pass_rate = passed / total if total else 0.0
        scores.append(
            ModuleScore(
                module_name=module_name,
                total=total,
                passed=passed,
                pass_rate=round(pass_rate, 4),
                score=round(pass_rate * 100, 2),
            )
        )
    return scores


def build_report(user_id=None, user_name=None, output_format="text", submission_id=None):
    """Run tests and build a ScoreReport."""
    import uuid

    results = run_tests()
    modules = compute_module_scores(results)
    total_score = round(sum(m.score for m in modules) / len(modules), 2) if modules else 0.0
    return ScoreReport(
        total_score=total_score,
        generated_at=datetime.now(timezone.utc).isoformat(),
        output_format=output_format,
        modules=modules,
        results=results,
        submission_id=submission_id or uuid.uuid4().hex,
        user_id=user_id,
        user_name=user_name,
    )


def format_report(report):
    """Render a ScoreReport as text or JSON according to ``report.output_format``."""
    if report.output_format == "json":
        return json.dumps(asdict(report), indent=2, ensure_ascii=False)

    lines = [
        "=" * 60,
        "Score Report",
        "=" * 60,
        f"Generated at : {report.generated_at}",
        f"Submission ID: {report.submission_id}",
        f"Employee ID  : {report.user_id or '-'}",
        f"Name         : {report.user_name or '-'}",
        "",
        f"{'Module':<20}{'Total':>8}{'Passed':>8}{'PassRate':>10}{'Score':>10}",
        "-" * 56,
    ]
    if not report.modules:
        lines.append("No tests found.")
    for m in report.modules:
        lines.append(
            f"{m.module_name:<20}{m.total:>8}{m.passed:>8}"
            f"{m.pass_rate * 100:>9.2f}%{m.score:>10.2f}"
        )
    failed = [r for r in report.results if not r.passed]
    if failed:
        lines.append("")
        lines.append("Failed tests:")
        for r in failed:
            lines.append(f"  - {r.test_id}")
    lines.append("")
    lines.append(f"Total score: {report.total_score:.2f} / 100")
    lines.append("=" * 60)
    return "\n".join(lines)


def write_report(report, path):
    """Write the formatted report to ``path``."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(format_report(report))
        fh.write("\n")
