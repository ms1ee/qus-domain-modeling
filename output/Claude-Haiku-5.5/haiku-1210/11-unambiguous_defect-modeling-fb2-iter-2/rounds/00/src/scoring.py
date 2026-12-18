"""Local scoring: runs the unit tests, computes module pass rates and scores.

Each test file ``tests/test_<module>.py`` belongs to the module ``<module>``.
Module score = pass rate * 100; total score = mean of module scores.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import io
import json
import sys
import unittest
import uuid
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Iterator, List, Optional, Union

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_TESTS_DIR = PROJECT_ROOT / "tests"
TEST_FILE_PATTERN = "test_*.py"
TEST_MODULE_PREFIX = "test_"
RATIO_PLACES = Decimal("0.0001")
SCORE_PLACES = Decimal("0.01")


@dataclass
class User:
    """Identity of the person who makes a submission."""

    employee_id: str
    name: str


@dataclass
class UnitTest:
    """Outcome of a single unit test."""

    test_name: str
    scenario_type: str
    passed: bool
    module_name: str = ""


@dataclass
class ModuleScore:
    """Pass rate and score of one functional module."""

    module_name: str
    pass_rate: Decimal
    score: Decimal
    total_tests: int
    passed_tests: int


@dataclass
class ScoreReport:
    """Aggregated scores of a submission."""

    total_score: Decimal
    generated_at: dt.datetime
    module_scores: List[ModuleScore] = field(default_factory=list)


@dataclass
class Submission:
    """One scoring run, optionally tied to a user identity."""

    submission_id: str
    submitted_at: dt.datetime
    user: Optional[User]
    report: ScoreReport
    unit_tests: List[UnitTest] = field(default_factory=list)


def _iter_tests(suite: Union[unittest.TestSuite, unittest.TestCase]) -> Iterator[unittest.TestCase]:
    """Yield every individual test case from a (possibly nested) suite."""
    if isinstance(suite, unittest.TestCase):
        yield suite
        return
    for item in suite:
        yield from _iter_tests(item)


def _scenario_type(test_name: str) -> str:
    """Classify a test as normal, abnormal or boundary from its name."""
    lowered = test_name.lower()
    if "boundary" in lowered or "edge" in lowered:
        return "boundary"
    if any(key in lowered for key in ("abnormal", "error", "invalid", "raises", "unsupported")):
        return "abnormal"
    return "normal"


def _module_from_test_id(test_id: str) -> str:
    """Derive the module name from a test id such as 'test_utils.TestX.test_y'."""
    top = test_id.split(".")[0]
    if top.startswith(TEST_MODULE_PREFIX):
        top = top[len(TEST_MODULE_PREFIX):]
    return top


def run_unit_tests(tests_dir: Union[str, Path, None] = None) -> List[UnitTest]:
    """Discover and run all unit tests, returning one outcome per test case.

    Test output is suppressed so that only the scoring report is displayed.
    Returns an empty list if the tests directory does not exist.
    """
    tests_path = Path(tests_dir) if tests_dir is not None else DEFAULT_TESTS_DIR
    if not tests_path.is_dir():
        return []

    for path in (str(PROJECT_ROOT), str(tests_path)):
        if path not in sys.path:
            sys.path.insert(0, path)

    loader = unittest.TestLoader()
    suite = loader.discover(
        start_dir=str(tests_path),
        pattern=TEST_FILE_PATTERN,
        top_level_dir=str(tests_path),
    )

    outcomes: List[UnitTest] = []
    for case in _iter_tests(suite):
        result = unittest.TestResult()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            case.run(result)
        test_id = case.id()
        short_name = test_id.split(".")[-1]
        outcomes.append(
            UnitTest(
                test_name=test_id,
                scenario_type=_scenario_type(short_name),
                passed=result.wasSuccessful(),
                module_name=_module_from_test_id(test_id),
            )
        )
    return outcomes


def compute_module_scores(outcomes: List[UnitTest]) -> List[ModuleScore]:
    """Compute pass rate and score for each module, sorted by module name."""
    grouped: dict = {}
    for outcome in outcomes:
        grouped.setdefault(outcome.module_name, []).append(outcome)

    scores: List[ModuleScore] = []
    for module_name in sorted(grouped):
        tests = grouped[module_name]
        total = len(tests)
        passed = sum(1 for t in tests if t.passed)
        ratio = (Decimal(passed) / Decimal(total)).quantize(RATIO_PLACES, rounding=ROUND_HALF_UP)
        score = (ratio * Decimal(100)).quantize(SCORE_PLACES, rounding=ROUND_HALF_UP)
        scores.append(
            ModuleScore(
                module_name=module_name,
                pass_rate=ratio,
                score=score,
                total_tests=total,
                passed_tests=passed,
            )
        )
    return scores


def compute_total_score(module_scores: List[ModuleScore]) -> Decimal:
    """Return the mean module score, rounded to two decimal places."""
    if not module_scores:
        return Decimal("0.00").quantize(SCORE_PLACES)
    total = sum((m.score for m in module_scores), Decimal("0"))
    return (total / Decimal(len(module_scores))).quantize(SCORE_PLACES, rounding=ROUND_HALF_UP)


def build_submission(outcomes: List[UnitTest], user: Optional[User] = None) -> Submission:
    """Create a submission with module scores, total score and timestamps."""
    now = dt.datetime.now()
    module_scores = compute_module_scores(outcomes)
    report = ScoreReport(
        total_score=compute_total_score(module_scores),
        generated_at=now,
        module_scores=module_scores,
    )
    return Submission(
        submission_id=uuid.uuid4().hex,
        submitted_at=now,
        user=user,
        report=report,
        unit_tests=list(outcomes),
    )


def submission_to_dict(submission: Submission) -> dict:
    """Convert a submission into a JSON-serializable dictionary."""
    user = None
    if submission.user is not None:
        user = {"employeeId": submission.user.employee_id, "name": submission.user.name}
    return {
        "submissionId": submission.submission_id,
        "submittedAt": submission.submitted_at.isoformat(timespec="seconds"),
        "user": user,
        "scoreReport": {
            "totalScore": str(submission.report.total_score),
            "generatedAt": submission.report.generated_at.isoformat(timespec="seconds"),
            "moduleScores": [
                {
                    "moduleName": m.module_name,
                    "passRate": str(m.pass_rate),
                    "score": str(m.score),
                    "totalTests": m.total_tests,
                    "passedTests": m.passed_tests,
                }
                for m in submission.report.module_scores
            ],
        },
        "unitTests": [
            {
                "testName": t.test_name,
                "scenarioType": t.scenario_type,
                "passed": t.passed,
                "module": t.module_name,
            }
            for t in submission.unit_tests
        ],
    }


def format_report(submission: Submission) -> str:
    """Return a human-readable text report."""
    lines = ["=" * 60, "Local Score Report", "=" * 60]
    if submission.user is not None:
        lines.append(f"Employee ID : {submission.user.employee_id or '-'}")
        lines.append(f"Name        : {submission.user.name or '-'}")
    lines.append(f"Submission  : {submission.submission_id}")
    lines.append(f"Generated at: {submission.report.generated_at.isoformat(timespec='seconds')}")
    lines.append("-" * 60)
    if not submission.report.module_scores:
        lines.append("No unit tests were found.")
    for m in submission.report.module_scores:
        lines.append(
            f"{m.module_name:<20} pass rate {m.pass_rate * 100:>7.2f}%  "
            f"({m.passed_tests}/{m.total_tests})  score {m.score}"
        )
    failed = [t for t in submission.unit_tests if not t.passed]
    if failed:
        lines.append("-" * 60)
        lines.append("Failed tests:")
        for t in failed:
            lines.append(f"  - {t.test_name} [{t.scenario_type}]")
    lines.append("-" * 60)
    lines.append(f"TOTAL SCORE : {submission.report.total_score} / 100.00")
    lines.append("=" * 60)
    return "\n".join(lines)


def save_report(submission: Submission, path: Union[str, Path]) -> Path:
    """Write the submission as a JSON file and return its path."""
    output = Path(path)
    if output.parent and not output.parent.exists():
        output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8") as handle:
        json.dump(submission_to_dict(submission), handle, ensure_ascii=False, indent=2)
    return output
