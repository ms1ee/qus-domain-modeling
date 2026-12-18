"""Local automated test runner and score reporter.

Runs the unit tests under ``tests/``, groups the results by functional
module, computes pass rates and scores, and produces a total score.
"""

import os
import sys
import unittest
from dataclasses import dataclass, asdict, field
from datetime import datetime, timezone
from typing import List

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")

# Functional modules that are scored, in report order.
MODULES = [
    "compare_numbers",
    "filter_data",
    "create_adder",
    "extract_unique",
    "recursive_replace",
    "batch_map_replace",
]


@dataclass
class TestOutcome:
    testId: str
    name: str
    category: str
    module: str
    passed: bool


@dataclass
class ModuleScore:
    module: str
    total: int
    passed: int
    passRate: float
    score: float


@dataclass
class ScoreReport:
    totalScore: float
    generatedAt: str
    modules: List[ModuleScore] = field(default_factory=list)
    unassignedTests: int = 0

    def to_dict(self) -> dict:
        return asdict(self)


class _RecordingResult(unittest.TestResult):
    """TestResult that records the outcome of every executed test."""

    def __init__(self):
        super().__init__()
        self.outcomes: List[TestOutcome] = []

    def _record(self, test, passed: bool) -> None:
        module_name = type(test).__module__ or "unknown"
        module_name = module_name.rsplit(".", 1)[-1]
        test_name = test.id() if hasattr(test, "id") else str(test)
        self.outcomes.append(TestOutcome(
            testId=test_name,
            name=getattr(test, "_testMethodName", test_name),
            category=module_name,
            module=_assign_module(module_name),
            passed=passed,
        ))

    def addSuccess(self, test):
        super().addSuccess(test)
        self._record(test, True)

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self._record(test, False)

    def addError(self, test, err):
        super().addError(test, err)
        self._record(test, False)


def _assign_module(test_module_name: str) -> str:
    """Map a test module name (e.g. test_filter_data) to a functional module."""
    for module in MODULES:
        if module in test_module_name:
            return module
    return "unassigned"


def run_tests(tests_dir: str = None) -> List[TestOutcome]:
    """Discover and run all tests, returning per-test outcomes."""
    tests_dir = tests_dir or TESTS_DIR
    if not os.path.isdir(tests_dir):
        return []
    for path in (PROJECT_ROOT, tests_dir):
        if path not in sys.path:
            sys.path.insert(0, path)

    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=tests_dir, pattern="test*.py",
                            top_level_dir=tests_dir)
    result = _RecordingResult()
    suite.run(result)
    return result.outcomes


def build_report(outcomes: List[TestOutcome]) -> ScoreReport:
    """Compute module pass rates, module scores and the total score."""
    module_scores = []
    for module in MODULES:
        related = [o for o in outcomes if o.module == module]
        total = len(related)
        passed = sum(1 for o in related if o.passed)
        rate = passed / total if total else 0.0
        module_scores.append(ModuleScore(
            module=module,
            total=total,
            passed=passed,
            passRate=round(rate, 4),
            score=round(rate * 100.0, 2),
        ))
    total_score = round(
        sum(s.score for s in module_scores) / len(MODULES), 2
    ) if MODULES else 0.0
    unassigned = sum(1 for o in outcomes if o.module == "unassigned")
    return ScoreReport(
        totalScore=total_score,
        generatedAt=datetime.now(timezone.utc).isoformat(),
        modules=module_scores,
        unassignedTests=unassigned,
    )


def format_report(report: ScoreReport) -> str:
    """Render a score report as a human-readable table."""
    lines = [
        "=" * 64,
        f"{'Module':<22}{'Passed':>8}{'Total':>8}{'PassRate':>12}{'Score':>10}",
        "-" * 64,
    ]
    for s in report.modules:
        lines.append(
            f"{s.module:<22}{s.passed:>8}{s.total:>8}"
            f"{s.passRate * 100:>11.2f}%{s.score:>10.2f}"
        )
    lines.append("-" * 64)
    lines.append(f"{'TOTAL SCORE':<22}{report.totalScore:>40.2f}")
    if report.unassignedTests:
        lines.append(f"Note: {report.unassignedTests} test(s) not mapped to a module.")
    lines.append("=" * 64)
    return "\n".join(lines)


def run_and_score(tests_dir: str = None):
    """Run tests and return (outcomes, report)."""
    outcomes = run_tests(tests_dir)
    return outcomes, build_report(outcomes)
