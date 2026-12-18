"""Test execution and local score reporting.

Runs the unittest suite located in the tests/ directory, records the outcome of
every test case, groups results per test module, and computes module pass rates
and a total score.
"""

import datetime as _dt
import json
import os
import sys
import traceback
import unittest
from dataclasses import asdict, dataclass, field

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")

STATUS_PASSED = "passed"
STATUS_FAILED = "failed"
STATUS_ERROR = "error"
STATUS_SKIPPED = "skipped"

_ABNORMAL_KEYWORDS = ("error", "invalid", "raise", "fail", "bad", "wrong", "type")
_BOUNDARY_KEYWORDS = ("boundary", "edge", "empty", "limit", "zero", "max", "min")


@dataclass
class TestCaseResult:
    id: str
    module: str
    name: str
    scenario_type: str
    expected_result: str
    passed: bool
    status: str
    message: str = ""


@dataclass
class ModuleScore:
    module_name: str
    pass_rate: float
    score: float
    passed_count: int
    total_count: int


@dataclass
class ScoreReport:
    total_score: float
    overall_pass_rate: float
    generated_at: str
    output_format: str
    module_scores: list = field(default_factory=list)
    results: list = field(default_factory=list)

    def to_dict(self):
        return {
            "totalScore": self.total_score,
            "overallPassRate": self.overall_pass_rate,
            "generatedAt": self.generated_at,
            "outputFormat": self.output_format,
            "moduleScores": [asdict(m) for m in self.module_scores],
            "testCases": [asdict(r) for r in self.results],
        }


def _ensure_sys_path(path):
    if path not in sys.path:
        sys.path.insert(0, path)


def _classify_scenario(name):
    lowered = name.lower()
    if any(key in lowered for key in _ABNORMAL_KEYWORDS):
        return "abnormal"
    if any(key in lowered for key in _BOUNDARY_KEYWORDS):
        return "boundary"
    return "normal"


def _expected_result(test):
    method = getattr(test, test._testMethodName, None) if hasattr(test, "_testMethodName") else None
    doc = getattr(method, "__doc__", None) or ""
    lines = [line.strip() for line in doc.strip().splitlines() if line.strip()]
    return lines[0] if lines else ""


class _RecordingResult(unittest.TestResult):
    """TestResult that records the outcome of every test case."""

    def __init__(self):
        super().__init__()
        self.records = []

    def _record(self, test, status, err=None, message=""):
        if err is not None:
            message = "".join(traceback.format_exception_only(err[0], err[1])).strip()
        name = getattr(test, "_testMethodName", test.id().split(".")[-1])
        module = type(test).__module__.split(".")[-1]
        self.records.append(
            TestCaseResult(
                id=test.id(),
                module=module,
                name=name,
                scenario_type=_classify_scenario(name),
                expected_result=_expected_result(test),
                passed=(status == STATUS_PASSED),
                status=status,
                message=message,
            )
        )

    def addSuccess(self, test):
        super().addSuccess(test)
        self._record(test, STATUS_PASSED)

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self._record(test, STATUS_FAILED, err)

    def addError(self, test, err):
        super().addError(test, err)
        self._record(test, STATUS_ERROR, err)

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self._record(test, STATUS_SKIPPED, message=str(reason))

    def addExpectedFailure(self, test, err):
        super().addExpectedFailure(test, err)
        self._record(test, STATUS_PASSED)

    def addUnexpectedSuccess(self, test):
        super().addUnexpectedSuccess(test)
        self._record(test, STATUS_FAILED, message="unexpected success")


def run_test_suite(tests_dir=DEFAULT_TESTS_DIR):
    """Discover and run all unit tests under ``tests_dir``.

    Returns a list of TestCaseResult. Returns an empty list if the directory
    does not exist or contains no tests.
    """
    if not os.path.isdir(tests_dir):
        return []
    _ensure_sys_path(PROJECT_ROOT)
    _ensure_sys_path(tests_dir)
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=tests_dir, pattern="test*.py", top_level_dir=tests_dir)
    result = _RecordingResult()
    suite.run(result)
    return result.records


def build_report(results, output_format="text"):
    """Compute per-module scores and the total score from test results.

    Module pass rate = passed / total for the module; module score = pass rate * 100.
    Total score = mean of module scores (each module weighted equally).
    Overall pass rate = passed test cases / all test cases.
    """
    if output_format not in ("text", "json"):
        raise ValueError("output_format must be 'text' or 'json'")

    grouped = {}
    for record in results:
        grouped.setdefault(record.module, []).append(record)

    module_scores = []
    for module in sorted(grouped):
        items = grouped[module]
        total = len(items)
        passed = sum(1 for r in items if r.passed)
        rate = passed / total if total else 0.0
        module_scores.append(
            ModuleScore(
                module_name=module,
                pass_rate=round(rate, 4),
                score=round(rate * 100, 2),
                passed_count=passed,
                total_count=total,
            )
        )

    if module_scores:
        total_score = round(sum(m.score for m in module_scores) / len(module_scores), 2)
    else:
        total_score = 0.0

    if results:
        overall = round(sum(1 for r in results if r.passed) / len(results), 4)
    else:
        overall = 0.0

    return ScoreReport(
        total_score=total_score,
        overall_pass_rate=overall,
        generated_at=_dt.datetime.now().isoformat(timespec="seconds"),
        output_format=output_format,
        module_scores=module_scores,
        results=list(results),
    )


def render_text(report):
    """Render a score report as a human-readable text table."""
    lines = []
    lines.append("=" * 60)
    lines.append("LOCAL SCORE REPORT")
    lines.append("=" * 60)
    lines.append(f"Generated at    : {report.generated_at}")
    lines.append(f"Overall pass    : {report.overall_pass_rate * 100:.2f}%")
    lines.append(f"Total score     : {report.total_score:.2f} / 100")
    lines.append("")
    if not report.module_scores:
        lines.append("No test cases were found.")
    else:
        header = f"{'Module':<40}{'Passed':>8}{'Total':>8}{'Rate':>9}{'Score':>9}"
        lines.append(header)
        lines.append("-" * len(header))
        for m in report.module_scores:
            lines.append(
                f"{m.module_name:<40}{m.passed_count:>8}{m.total_count:>8}"
                f"{m.pass_rate * 100:>8.2f}%{m.score:>9.2f}"
            )
    failed = [r for r in report.results if not r.passed]
    if failed:
        lines.append("")
        lines.append("Failed / non-passing cases:")
        for r in failed:
            first = r.message.splitlines()[-1] if r.message else ""
            lines.append(f"  [{r.status.upper()}] {r.id} ({r.scenario_type}) {first}")
    return "\n".join(lines)


def render_json(report):
    """Render a score report as indented JSON."""
    return json.dumps(report.to_dict(), indent=2, ensure_ascii=False)


def render(report):
    """Render a report using its configured output format."""
    if report.output_format == "json":
        return render_json(report)
    return render_text(report)
