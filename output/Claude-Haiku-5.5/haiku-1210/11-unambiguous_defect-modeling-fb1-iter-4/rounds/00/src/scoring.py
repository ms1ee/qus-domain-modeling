"""Local scoring: runs the unit tests in tests/ and computes module pass rates and scores.

Each test module (test_<module>.py) is treated as one functional module. Every module
receives an equal share of the maximum total score (100 points), multiplied by its pass rate.
"""

from __future__ import annotations

import io
import json
import sys
import unittest
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

ROOT_DIR = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT_DIR / "src"
TESTS_DIR = ROOT_DIR / "tests"
TEST_PATTERN = "test_*.py"
MAX_TOTAL_SCORE = 100.0
FORMATS = ("text", "json")
FAILED_LOAD_PREFIX = "unittest.loader._FailedTest."

# Status priority: a later record only replaces an earlier one when it is more severe.
_STATUS_PRIORITY = {"passed": 0, "skipped": 1, "failed": 2, "error": 2}


@dataclass
class UserIdentity:
    """Identity of the person submitting the run."""

    employee_id: str = ""
    name: str = ""


@dataclass
class Submission:
    """A single scoring submission."""

    identity: UserIdentity
    submitted_at: datetime


@dataclass
class TestCaseResult:
    """Outcome of one unit test case."""

    name: str
    module: str
    status: str  # passed / failed / error / skipped

    @property
    def passed(self) -> bool:
        return self.status == "passed"


@dataclass
class ModuleScore:
    """Pass rate and score of one functional module."""

    module: str
    total: int
    passed: int
    max_score: float

    @property
    def pass_rate(self) -> float:
        return self.passed / self.total if self.total else 0.0

    @property
    def score(self) -> float:
        return round(self.pass_rate * self.max_score, 2)


@dataclass
class ScoreReport:
    """Complete scoring report."""

    total_score: float
    generated_at: datetime
    output_format: str
    submission: Submission
    module_scores: List[ModuleScore] = field(default_factory=list)
    test_results: List[TestCaseResult] = field(default_factory=list)


def _ensure_import_paths() -> None:
    """Make the project root and src/ importable for the test modules."""
    for path in (str(ROOT_DIR), str(SRC_DIR)):
        if path not in sys.path:
            sys.path.insert(0, path)


def discover_suite() -> unittest.TestSuite:
    """Discover all unit tests under the tests/ directory."""
    _ensure_import_paths()
    if not TESTS_DIR.is_dir():
        return unittest.TestSuite()
    return unittest.TestLoader().discover(
        start_dir=str(TESTS_DIR),
        pattern=TEST_PATTERN,
        top_level_dir=str(TESTS_DIR),
    )


class _OutcomeCollector(unittest.TestResult):
    """TestResult that records the final status of every test case by id."""

    def __init__(self) -> None:
        super().__init__(stream=io.StringIO(), descriptions=False, verbosity=0)
        self.outcomes: Dict[str, str] = {}

    def _record(self, test: unittest.TestCase, status: str) -> None:
        test_id = test.id()
        current = self.outcomes.get(test_id)
        if current is None or _STATUS_PRIORITY[status] > _STATUS_PRIORITY[current]:
            self.outcomes[test_id] = status

    def addSuccess(self, test: unittest.TestCase) -> None:
        super().addSuccess(test)
        self._record(test, "passed")

    def addFailure(self, test: unittest.TestCase, err) -> None:
        super().addFailure(test, err)
        self._record(test, "failed")

    def addError(self, test: unittest.TestCase, err) -> None:
        super().addError(test, err)
        self._record(test, "error")

    def addSkip(self, test: unittest.TestCase, reason: str) -> None:
        super().addSkip(test, reason)
        self._record(test, "skipped")

    def addExpectedFailure(self, test: unittest.TestCase, err) -> None:
        super().addExpectedFailure(test, err)
        self._record(test, "passed")

    def addUnexpectedSuccess(self, test: unittest.TestCase) -> None:
        super().addUnexpectedSuccess(test)
        self._record(test, "failed")

    def addSubTest(self, test, subtest, err) -> None:
        super().addSubTest(test, subtest, err)
        if err is not None:
            self._record(test, "failed")


def _run_collected_tests() -> Dict[str, str]:
    """Run all discovered tests silently and return {test_id: status}."""
    suite = discover_suite()
    collector = _OutcomeCollector()
    suite.run(collector)
    return collector.outcomes


def _module_of(test_id: str) -> str:
    """Map a test id to a functional module name (e.g. test_utils.X.test_y -> utils)."""
    if test_id.startswith(FAILED_LOAD_PREFIX):
        module = test_id[len(FAILED_LOAD_PREFIX):]
    else:
        module = test_id.split(".")[0]
    if module.startswith("test_"):
        module = module[len("test_"):]
    return module or "unknown"


def build_report(identity: Optional[UserIdentity] = None, output_format: str = "text") -> ScoreReport:
    """Run the tests and build a ScoreReport for the given identity.

    Raises:
        ValueError: if output_format is not 'text' or 'json'.
    """
    if output_format not in FORMATS:
        raise ValueError(f"output_format must be one of {FORMATS}")
    identity = identity or UserIdentity()
    submitted_at = datetime.now()

    outcomes = _run_collected_tests()
    results = [
        TestCaseResult(name=test_id, module=_module_of(test_id), status=status)
        for test_id, status in sorted(outcomes.items())
    ]

    counts: Dict[str, List[int]] = {}
    for result in results:
        entry = counts.setdefault(result.module, [0, 0])
        entry[0] += 1
        if result.passed:
            entry[1] += 1

    max_per_module = MAX_TOTAL_SCORE / len(counts) if counts else 0.0
    module_scores = [
        ModuleScore(module=name, total=total, passed=passed, max_score=max_per_module)
        for name, (total, passed) in sorted(counts.items())
    ]
    total_score = round(sum(m.score for m in module_scores), 2)

    return ScoreReport(
        total_score=total_score,
        generated_at=datetime.now(),
        output_format=output_format,
        submission=Submission(identity=identity, submitted_at=submitted_at),
        module_scores=module_scores,
        test_results=results,
    )


def format_text(report: ScoreReport) -> str:
    """Render the report as human-readable text."""
    identity = report.submission.identity
    lines = [
        "=== Local Score Report ===",
        f"Employee ID : {identity.employee_id or 'N/A'}",
        f"Name        : {identity.name or 'N/A'}",
        f"Submitted at: {report.submission.submitted_at.isoformat(timespec='seconds')}",
        f"Generated at: {report.generated_at.isoformat(timespec='seconds')}",
        "",
        f"{'Module':<20}{'Passed':>8}{'Total':>8}{'Pass rate':>12}{'Score':>10}",
    ]
    for m in report.module_scores:
        lines.append(
            f"{m.module:<20}{m.passed:>8}{m.total:>8}{m.pass_rate * 100:>11.2f}%{m.score:>10.2f}"
        )
    if not report.module_scores:
        lines.append("(no test cases were discovered)")
    lines.append("")
    lines.append(f"Total score: {report.total_score:.2f} / {MAX_TOTAL_SCORE:.0f}")

    failing = [r for r in report.test_results if not r.passed]
    if failing:
        lines.append("")
        lines.append("Failed / skipped test cases:")
        for r in failing:
            lines.append(f"  - {r.name} [{r.status}]")
    return "\n".join(lines)


def format_json(report: ScoreReport) -> str:
    """Render the report as a JSON document."""
    identity = report.submission.identity
    data = {
        "employeeId": identity.employee_id,
        "name": identity.name,
        "submittedAt": report.submission.submitted_at.isoformat(timespec="seconds"),
        "generatedAt": report.generated_at.isoformat(timespec="seconds"),
        "totalScore": report.total_score,
        "maxScore": MAX_TOTAL_SCORE,
        "modules": [
            {
                "module": m.module,
                "passed": m.passed,
                "total": m.total,
                "passRate": round(m.pass_rate, 4),
                "score": m.score,
            }
            for m in report.module_scores
        ],
        "testCases": [
            {"name": r.name, "module": r.module, "status": r.status, "passed": r.passed}
            for r in report.test_results
        ],
    }
    return json.dumps(data, indent=2, ensure_ascii=False)


def format_report(report: ScoreReport) -> str:
    """Render the report using its output_format."""
    if report.output_format == "json":
        return format_json(report)
    return format_text(report)


def write_report(report: ScoreReport, path: str) -> None:
    """Write the formatted report to a file, creating parent directories as needed."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(format_report(report) + "\n", encoding="utf-8")


def all_passed(report: ScoreReport) -> bool:
    """True when at least one test ran and every test passed."""
    return bool(report.test_results) and all(r.passed for r in report.test_results)
