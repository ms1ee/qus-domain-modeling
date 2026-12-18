"""Local automated test runner and score feedback.

Discovers the unit tests in the project's ``tests/`` directory, runs each
test case, groups results by functional module (``test_<module>.py`` maps to
module ``<module>``), and computes pass rates, per-module scores and a total
score.
"""

import os
import sys
import unittest
from dataclasses import dataclass, field
from datetime import datetime
from typing import Iterator, List, Optional

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")
TEST_FILE_PATTERN = "test_*.py"
TEST_MODULE_PREFIX = "test_"

if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)


@dataclass
class TestOutcome:
    """Result of a single test case."""

    test_id: str
    module: str
    passed: bool


@dataclass
class ModuleScore:
    """Aggregated pass rate and score for one functional module."""

    module: str
    total: int
    passed: int
    pass_rate: float
    score: float


@dataclass
class ScoreReport:
    """Total score and per-module breakdown."""

    total_score: float
    generated_at: datetime
    modules: List[ModuleScore] = field(default_factory=list)


def discover_tests(tests_dir: Optional[str] = None) -> unittest.TestSuite:
    """Discover all test cases under the tests directory."""
    directory = tests_dir or DEFAULT_TESTS_DIR
    loader = unittest.TestLoader()
    return loader.discover(
        start_dir=directory,
        pattern=TEST_FILE_PATTERN,
        top_level_dir=directory,
    )


def _iter_test_cases(suite: unittest.TestSuite) -> Iterator[unittest.TestCase]:
    """Flatten a (possibly nested) test suite into individual test cases."""
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _iter_test_cases(item)
        else:
            yield item


def _module_name_from_test_id(test_id: str) -> str:
    """Derive the functional module name from a unittest test id."""
    top = test_id.split(".")[0]
    if top.startswith(TEST_MODULE_PREFIX):
        return top[len(TEST_MODULE_PREFIX):]
    return top


def run_tests(tests_dir: Optional[str] = None) -> List[TestOutcome]:
    """Run every discovered test case and return individual outcomes."""
    suite = discover_tests(tests_dir)
    outcomes: List[TestOutcome] = []
    for test in _iter_test_cases(suite):
        test_id = test.id()
        result = unittest.TestResult()
        test.run(result)
        passed = result.wasSuccessful() and not result.skipped
        outcomes.append(
            TestOutcome(
                test_id=test_id,
                module=_module_name_from_test_id(test_id),
                passed=passed,
            )
        )
    return outcomes


def compute_module_scores(outcomes: List[TestOutcome]) -> List[ModuleScore]:
    """Compute pass rate and score (0-100) for each module, sorted by name."""
    grouped: dict = {}
    for outcome in outcomes:
        total, passed = grouped.get(outcome.module, (0, 0))
        grouped[outcome.module] = (total + 1, passed + (1 if outcome.passed else 0))

    scores: List[ModuleScore] = []
    for module in sorted(grouped):
        total, passed = grouped[module]
        pass_rate = passed / total if total else 0.0
        scores.append(
            ModuleScore(
                module=module,
                total=total,
                passed=passed,
                pass_rate=round(pass_rate, 4),
                score=round(pass_rate * 100.0, 2),
            )
        )
    return scores


def compute_total_score(module_scores: List[ModuleScore]) -> float:
    """Total score is the mean of module scores (0-100)."""
    if not module_scores:
        return 0.0
    return round(sum(m.score for m in module_scores) / len(module_scores), 2)


def build_report(outcomes: List[TestOutcome]) -> ScoreReport:
    """Build a score report from test outcomes."""
    module_scores = compute_module_scores(outcomes)
    return ScoreReport(
        total_score=compute_total_score(module_scores),
        generated_at=datetime.now(),
        modules=module_scores,
    )


def generate_report(tests_dir: Optional[str] = None) -> ScoreReport:
    """Run all tests and return the resulting score report."""
    return build_report(run_tests(tests_dir))


def report_to_dict(report: ScoreReport) -> dict:
    """Convert a score report into a JSON-serializable dictionary."""
    return {
        "totalScore": report.total_score,
        "generatedAt": report.generated_at.isoformat(timespec="seconds"),
        "modules": [
            {
                "module": m.module,
                "total": m.total,
                "passed": m.passed,
                "passRate": m.pass_rate,
                "score": m.score,
            }
            for m in report.modules
        ],
    }


def format_report(report: ScoreReport) -> str:
    """Render a human-readable score summary."""
    lines = [
        "=" * 60,
        "Score Report",
        f"Generated at: {report.generated_at.isoformat(timespec='seconds')}",
        "-" * 60,
        f"{'Module':<24}{'Passed':>8}{'Total':>8}{'Pass Rate':>12}{'Score':>10}",
    ]
    if not report.modules:
        lines.append("No tests found.")
    for m in report.modules:
        lines.append(
            f"{m.module:<24}{m.passed:>8}{m.total:>8}"
            f"{m.pass_rate * 100:>11.2f}%{m.score:>10.2f}"
        )
    lines.append("-" * 60)
    lines.append(f"Total score: {report.total_score:.2f} / 100")
    lines.append("=" * 60)
    return "\n".join(lines)
