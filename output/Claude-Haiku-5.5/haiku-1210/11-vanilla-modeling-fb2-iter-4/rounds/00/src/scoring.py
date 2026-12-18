"""Local automated test scoring.

Discovers unit tests under the project ``tests/`` directory, runs every test
case, attributes results to functional modules (``test_<module>.py``), and
produces a score report with per-module pass rates and a total score.
"""

import io
import json
import os
import sys
import unittest
from dataclasses import dataclass, asdict, field
from datetime import datetime
from typing import Dict, List, Optional, Tuple

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")

# Modules that must always appear in the report, even without test results.
EXPECTED_MODULES = ["utils"]

PASSED = "passed"
FAILED = "failed"
SKIPPED = "skipped"


@dataclass
class TestOutcome:
    module: str
    test_id: str
    status: str


@dataclass
class ModuleScore:
    module: str
    total: int
    passed: int
    pass_rate: float  # 0.0 - 1.0
    score: float      # 0 - 100

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ScoreReport:
    total_score: float
    generated_at: str
    format: str
    employee_id: Optional[str] = None
    name: Optional[str] = None
    total_tests: int = 0
    passed_tests: int = 0
    module_scores: List[ModuleScore] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "totalScore": self.total_score,
            "generatedAt": self.generated_at,
            "format": self.format,
            "employeeId": self.employee_id,
            "name": self.name,
            "totalTests": self.total_tests,
            "passedTests": self.passed_tests,
            "moduleScores": [s.to_dict() for s in self.module_scores],
        }


def _ensure_project_on_path() -> None:
    if PROJECT_ROOT not in sys.path:
        sys.path.insert(0, PROJECT_ROOT)


def discover_suite(tests_dir: str = TESTS_DIR) -> unittest.TestSuite:
    """Discover all ``test_*.py`` test cases under ``tests_dir``."""
    if not os.path.isdir(tests_dir):
        return unittest.TestSuite()
    _ensure_project_on_path()
    loader = unittest.TestLoader()
    return loader.discover(tests_dir, pattern="test_*.py", top_level_dir=tests_dir)


def _flatten(suite) -> List[unittest.TestCase]:
    cases: List[unittest.TestCase] = []
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            cases.extend(_flatten(item))
        else:
            cases.append(item)
    return cases


def _module_of(case) -> str:
    if type(case).__name__ == "_FailedTest":
        # Import errors: the method name carries the module name.
        module_name = getattr(case, "_testMethodName", "unknown")
    else:
        module_name = type(case).__module__
    module = module_name.split(".")[-1]
    if module.startswith("test_"):
        module = module[len("test_"):]
    return module or "unknown"


def collect_outcomes(tests_dir: str = TESTS_DIR) -> List[TestOutcome]:
    """Run every discovered test case individually and record its outcome."""
    outcomes: List[TestOutcome] = []
    for case in _flatten(discover_suite(tests_dir)):
        result = unittest.TestResult()
        case.run(result)
        if result.errors or result.failures:
            status = FAILED
        elif result.skipped:
            status = SKIPPED
        else:
            status = PASSED
        outcomes.append(TestOutcome(_module_of(case), case.id(), status))
    return outcomes


def compute_scores(
    outcomes: List[TestOutcome],
    modules: Optional[List[str]] = None,
) -> Tuple[List[ModuleScore], float]:
    """Compute per-module scores and the overall total score (0-100)."""
    names = list(modules if modules is not None else EXPECTED_MODULES)
    for outcome in outcomes:
        if outcome.module not in names:
            names.append(outcome.module)

    scores: List[ModuleScore] = []
    for name in names:
        mine = [o for o in outcomes if o.module == name]
        total = len(mine)
        passed = sum(1 for o in mine if o.status == PASSED)
        rate = passed / total if total else 0.0
        scores.append(
            ModuleScore(
                module=name,
                total=total,
                passed=passed,
                pass_rate=round(rate, 4),
                score=round(rate * 100, 2),
            )
        )

    total_score = round(sum(s.score for s in scores) / len(scores), 2) if scores else 0.0
    return scores, total_score


def build_report(
    outcomes: List[TestOutcome],
    employee_id: Optional[str] = None,
    name: Optional[str] = None,
    fmt: str = "text",
) -> ScoreReport:
    """Build a ScoreReport from collected outcomes."""
    scores, total_score = compute_scores(outcomes)
    return ScoreReport(
        total_score=total_score,
        generated_at=datetime.now().isoformat(timespec="seconds"),
        format=fmt,
        employee_id=employee_id,
        name=name,
        total_tests=len(outcomes),
        passed_tests=sum(1 for o in outcomes if o.status == PASSED),
        module_scores=scores,
    )


def format_report(report: ScoreReport) -> str:
    """Render a report as text or JSON depending on ``report.format``."""
    if report.format == "json":
        return json.dumps(report.to_dict(), indent=2, ensure_ascii=False)

    identity = "N/A"
    if report.name or report.employee_id:
        identity = f"{report.name or 'N/A'} (ID: {report.employee_id or 'N/A'})"

    lines = [
        "=== Local Score Report ===",
        f"Submitter:    {identity}",
        f"Generated at: {report.generated_at}",
        "",
        f"{'Module':<20}{'Passed/Total':<16}{'PassRate':<12}{'Score':>8}",
        "-" * 56,
    ]
    for s in report.module_scores:
        lines.append(
            f"{s.module:<20}{str(s.passed) + '/' + str(s.total):<16}"
            f"{s.pass_rate * 100:>10.2f}%{s.score:>8.2f}"
        )
    lines.extend(
        [
            "-" * 56,
            f"Tests passed: {report.passed_tests}/{report.total_tests}",
            f"Total score:  {report.total_score:.2f} / 100",
        ]
    )
    return "\n".join(lines)


def write_report(report: ScoreReport, path: str) -> None:
    """Archive the formatted report to ``path``."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(format_report(report) + "\n")


def run_tests_verbose(tests_dir: str = TESTS_DIR, verbosity: int = 2) -> unittest.TestResult:
    """Run the full test suite with the standard text runner."""
    stream = sys.stdout
    runner = unittest.TextTestRunner(stream=stream, verbosity=verbosity)
    return runner.run(discover_suite(tests_dir))
