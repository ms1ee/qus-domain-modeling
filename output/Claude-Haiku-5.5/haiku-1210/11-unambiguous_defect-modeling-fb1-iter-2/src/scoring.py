"""Local scoring logic.

Discovers the unit tests located in the ``tests/`` directory, runs them,
computes per-module pass rates and scores, and produces a score report
that can be printed or archived as JSON.
"""

import datetime as dt
import json
import sys
import unittest
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Dict, Iterator, List, Optional

SRC_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SRC_DIR.parent
TESTS_DIR = PROJECT_ROOT / "tests"
REPORTS_DIR = PROJECT_ROOT / "reports"

# Modules that must always appear in the report, even without tests.
EXPECTED_MODULES = ("utils",)
TEST_PREFIX = "test_"

for _path in (SRC_DIR, PROJECT_ROOT):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))


@dataclass
class ModuleScore:
    """Score of a single functional module."""

    module_name: str
    total_tests: int
    passed_tests: int
    pass_rate: float
    score: float


@dataclass
class ScoreReport:
    """Complete score report of one scoring run."""

    submission_id: str
    employee_id: str
    user_name: str
    command_parameters: List[str]
    generated_at: str
    total_score: float
    pass_rate: float
    total_tests: int
    passed_tests: int
    module_scores: List[ModuleScore] = field(default_factory=list)


class _OutcomeRecorder(unittest.TestResult):
    """TestResult that records which test cases passed."""

    def __init__(self) -> None:
        super().__init__()
        self.passed_ids = set()

    def addSuccess(self, test) -> None:
        super().addSuccess(test)
        self.passed_ids.add(id(test))

    def addExpectedFailure(self, test, err) -> None:
        super().addExpectedFailure(test, err)
        self.passed_ids.add(id(test))


def _flatten(suite) -> Iterator[unittest.TestCase]:
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _flatten(item)
        else:
            yield item


def _module_key(test) -> str:
    """Map a test case to the functional module it verifies."""
    module_name = type(test).__module__
    if module_name.startswith("unittest"):
        # Import failure placeholder: the method name holds the module name.
        module_name = getattr(test, "_testMethodName", "") or ""
    name = module_name.split(".")[-1]
    if name.startswith(TEST_PREFIX):
        name = name[len(TEST_PREFIX):]
    return name or "unknown"


def discover_tests(tests_dir: Path = TESTS_DIR) -> unittest.TestSuite:
    """Discover all unit tests in ``tests_dir``. Returns an empty suite if missing."""
    if not Path(tests_dir).is_dir():
        return unittest.TestSuite()
    loader = unittest.TestLoader()
    return loader.discover(
        start_dir=str(tests_dir),
        pattern="test*.py",
        top_level_dir=str(tests_dir),
    )


def _rate(passed: int, total: int) -> float:
    return passed / total if total else 0.0


def build_report(
    employee_id: str = "",
    user_name: str = "",
    command_parameters: Optional[List[str]] = None,
    tests_dir: Path = TESTS_DIR,
) -> ScoreReport:
    """Run the test suite and build a ScoreReport.

    Each module's score is its pass rate multiplied by 100. The total score is
    the average of all module scores; the overall pass rate is the ratio of
    passed tests to all tests.
    """
    suite = discover_tests(tests_dir)

    totals: Dict[str, int] = {name: 0 for name in EXPECTED_MODULES}
    all_cases = list(_flatten(suite))
    for case in all_cases:
        key = _module_key(case)
        totals[key] = totals.get(key, 0) + 1

    recorder = _OutcomeRecorder()
    if all_cases:
        suite.run(recorder)

    passed_by_module: Dict[str, int] = {name: 0 for name in totals}
    for case in all_cases:
        if id(case) in recorder.passed_ids:
            key = _module_key(case)
            passed_by_module[key] = passed_by_module.get(key, 0) + 1

    module_scores: List[ModuleScore] = []
    for name in sorted(totals):
        total = totals[name]
        passed = passed_by_module.get(name, 0)
        rate = _rate(passed, total)
        module_scores.append(
            ModuleScore(
                module_name=name,
                total_tests=total,
                passed_tests=passed,
                pass_rate=round(rate * 100, 2) / 100,
                score=round(rate * 100, 2),
            )
        )

    total_tests = sum(m.total_tests for m in module_scores)
    passed_tests = sum(m.passed_tests for m in module_scores)
    overall_rate = _rate(passed_tests, total_tests)
    total_score = (
        sum(m.score for m in module_scores) / len(module_scores) if module_scores else 0.0
    )

    return ScoreReport(
        submission_id=str(uuid.uuid4()),
        employee_id=employee_id,
        user_name=user_name,
        command_parameters=list(command_parameters or []),
        generated_at=dt.datetime.now().isoformat(timespec="seconds"),
        total_score=round(total_score, 2),
        pass_rate=round(overall_rate, 4),
        total_tests=total_tests,
        passed_tests=passed_tests,
        module_scores=module_scores,
    )


def format_report(report: ScoreReport) -> str:
    """Render a ScoreReport as human-readable text."""
    lines = [
        "=" * 60,
        "Score Report",
        "=" * 60,
        f"Generated at : {report.generated_at}",
        f"Submission ID: {report.submission_id}",
        f"Employee ID  : {report.employee_id or '-'}",
        f"Name         : {report.user_name or '-'}",
        "",
        "Module Scores:",
    ]
    if not report.module_scores:
        lines.append("  (no modules)")
    for m in report.module_scores:
        lines.append(
            f"  {m.module_name:<20} {m.passed_tests}/{m.total_tests} passed, "
            f"pass rate {m.pass_rate * 100:.2f}%, score {m.score:.2f}"
        )
    lines += [
        "",
        f"Tests: {report.passed_tests}/{report.total_tests} passed",
        f"Overall pass rate: {report.pass_rate * 100:.2f}%",
        f"TOTAL SCORE: {report.total_score:.2f} / 100",
        "=" * 60,
    ]
    return "\n".join(lines)


def save_report(report: ScoreReport, reports_dir: Path = REPORTS_DIR) -> Path:
    """Archive the report as JSON in ``reports_dir`` and return the file path."""
    reports_dir = Path(reports_dir)
    reports_dir.mkdir(parents=True, exist_ok=True)
    path = reports_dir / f"score_{report.submission_id}.json"
    with path.open("w", encoding="utf-8") as fh:
        json.dump(asdict(report), fh, ensure_ascii=False, indent=2)
    return path


def report_to_json(report: ScoreReport) -> str:
    """Serialize a ScoreReport to a JSON string."""
    return json.dumps(asdict(report), ensure_ascii=False, indent=2)
