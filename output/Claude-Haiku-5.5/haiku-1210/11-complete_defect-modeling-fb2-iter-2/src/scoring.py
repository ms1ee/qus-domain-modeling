"""Local automated test runner and score feedback.

Discovers the unit tests in the ``tests/`` directory, records the outcome and
execution time of every test case, computes per-module pass rates and scores,
and produces a total score.
"""

import io
import json
import sys
import time
import unittest
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import List, Optional

ROOT_DIR = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT_DIR / "src"
TESTS_DIR = ROOT_DIR / "tests"

MODULE_NAMES = (
    "compare_numbers",
    "filter_data",
    "create_adder",
    "extract_unique",
    "recursive_replace",
    "batch_map_replace",
)
TEST_PREFIX = "test_"


@dataclass
class TestResult:
    """Outcome of a single test case."""

    name: str
    module: str
    passed: bool
    executionTime: float


@dataclass
class ModuleScore:
    """Pass rate and score for one functional module."""

    module: str
    totalTests: int
    passedTests: int
    passRate: float
    score: float


@dataclass
class ScoreReport:
    """Aggregated score report."""

    totalScore: float
    generatedAt: str
    modules: List[ModuleScore] = field(default_factory=list)
    results: List[TestResult] = field(default_factory=list)


def _ensure_paths() -> None:
    """Make both the project root and src/ importable for test modules."""
    for path in (str(ROOT_DIR), str(SRC_DIR)):
        if path not in sys.path:
            sys.path.insert(0, path)


def _module_of(test) -> str:
    """Map a test case to its functional module name (e.g. 'compare_numbers')."""
    target = getattr(test, "test_case", test)  # unwrap subTest objects
    if isinstance(target, unittest.loader._FailedTest):
        name = target._testMethodName
    else:
        name = type(target).__module__
    name = name.rsplit(".", 1)[-1]
    if name.startswith(TEST_PREFIX):
        name = name[len(TEST_PREFIX):]
    return name


class _RecordingResult(unittest.TestResult):
    """TestResult that records per-test outcome and execution time."""

    def __init__(self) -> None:
        super().__init__(stream=io.StringIO(), descriptions=False, verbosity=0)
        self.records: List[TestResult] = []
        self._start = 0.0

    def startTest(self, test) -> None:
        super().startTest(test)
        self._start = time.perf_counter()

    def _record(self, test, passed: bool) -> None:
        elapsed = time.perf_counter() - self._start
        self.records.append(
            TestResult(
                name=test.id(),
                module=_module_of(test),
                passed=passed,
                executionTime=round(elapsed, 6),
            )
        )

    def addSuccess(self, test) -> None:
        super().addSuccess(test)
        self._record(test, True)

    def addFailure(self, test, err) -> None:
        super().addFailure(test, err)
        self._record(test, False)

    def addError(self, test, err) -> None:
        super().addError(test, err)
        self._record(test, False)

    def addSkip(self, test, reason) -> None:
        super().addSkip(test, reason)
        self._record(test, False)

    def addUnexpectedSuccess(self, test) -> None:
        super().addUnexpectedSuccess(test)
        self._record(test, False)


def run_tests(tests_dir: Path = TESTS_DIR) -> List[TestResult]:
    """Discover and run all tests under ``tests_dir``; return per-test results."""
    _ensure_paths()
    tests_dir = Path(tests_dir)
    if not tests_dir.is_dir():
        return []
    loader = unittest.TestLoader()
    suite = loader.discover(
        start_dir=str(tests_dir),
        pattern="test*.py",
        top_level_dir=str(tests_dir),
    )
    result = _RecordingResult()
    suite.run(result)
    return result.records


def compute_module_scores(results: List[TestResult]) -> List[ModuleScore]:
    """Compute pass rate and score (0-100) for each functional module.

    A module without any test cases scores 0.
    """
    scores = []
    for module in MODULE_NAMES:
        mine = [r for r in results if r.module == module]
        total = len(mine)
        passed = sum(1 for r in mine if r.passed)
        rate = passed / total if total else 0.0
        scores.append(
            ModuleScore(
                module=module,
                totalTests=total,
                passedTests=passed,
                passRate=round(rate, 4),
                score=round(rate * 100.0, 2),
            )
        )
    return scores


def generate_report(tests_dir: Path = TESTS_DIR) -> ScoreReport:
    """Run the tests and build a complete score report."""
    results = run_tests(tests_dir)
    modules = compute_module_scores(results)
    total = round(sum(m.score for m in modules) / len(modules), 2) if modules else 0.0
    return ScoreReport(
        totalScore=total,
        generatedAt=datetime.now().isoformat(timespec="seconds"),
        modules=modules,
        results=results,
    )


def format_report(report: ScoreReport) -> str:
    """Render a human-readable score report."""
    lines = [
        "=== Score Report ===",
        f"Generated at: {report.generatedAt}",
        "",
        f"{'Module':<20} {'Passed/Total':>14} {'Pass Rate':>10} {'Score':>8}",
        "-" * 56,
    ]
    for m in report.modules:
        lines.append(
            f"{m.module:<20} {f'{m.passedTests}/{m.totalTests}':>14} "
            f"{m.passRate * 100:>9.2f}% {m.score:>8.2f}"
        )
    lines.append("-" * 56)
    total_tests = sum(m.totalTests for m in report.modules)
    total_passed = sum(m.passedTests for m in report.modules)
    lines.append(f"Test cases: {total_passed}/{total_tests} passed")
    lines.append(f"Total score: {report.totalScore:.2f} / 100")
    return "\n".join(lines)


def report_to_dict(report: ScoreReport) -> dict:
    """Convert a score report to a JSON-serializable dict."""
    return asdict(report)


def write_report(report: ScoreReport, path: Path) -> Path:
    """Write the score report as JSON to ``path`` and return the path."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(report_to_dict(report), fh, indent=2, ensure_ascii=False)
    return path
