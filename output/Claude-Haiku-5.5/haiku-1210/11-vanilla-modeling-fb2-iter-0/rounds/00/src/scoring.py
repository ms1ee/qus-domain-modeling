"""Local scoring script.

Runs the unit tests in ``tests/``, groups the results by functional module,
computes module pass rates and scores, and builds a score report.

Convention: each functional module has a test class named ``Test<Operation>``
(for example ``TestCompareNumbers``) inside the ``tests/`` directory.
"""

from __future__ import annotations

import datetime as _dt
import json
import sys
import unittest
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

PROJECT_ROOT = Path(__file__).resolve().parent.parent
TESTS_DIR = PROJECT_ROOT / "tests"

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.app_info import get_platform  # noqa: E402

# (display name, operation name in src/utils.py, test class name)
MODULE_TEST_CLASSES: Tuple[Tuple[str, str, str], ...] = (
    ("Numeric Comparator", "compare_numbers", "TestCompareNumbers"),
    ("Conditional Filter", "filter_data", "TestFilterData"),
    ("Dynamic Adder Generator", "create_adder", "TestCreateAdder"),
    ("Unique List Extractor", "extract_unique", "TestExtractUnique"),
    ("Recursive Replacer", "recursive_replace", "TestRecursiveReplace"),
    ("Batch Mapper & Replacer", "batch_map_replace", "TestBatchMapReplace"),
)

SCENARIO_TYPES = ("normal", "abnormal", "boundary")


@dataclass
class UnitTestOutcome:
    """Result of a single unit test."""

    test_id: str
    class_name: str
    method_name: str
    scenario_type: str
    passed: bool


@dataclass
class ModuleScore:
    """Score of one functional module."""

    display_name: str
    module_name: str
    test_class: str
    total_tests: int
    passed_tests: int
    pass_rate: float
    score: float
    scenarios: Dict[str, Dict[str, int]] = field(default_factory=dict)


@dataclass
class ScoreReport:
    """Complete score report."""

    platform_name: str
    platform_version: str
    employee_id: Optional[str]
    user_name: Optional[str]
    generated_at: str
    module_scores: List[ModuleScore]
    total_tests: int
    total_passed: int
    total_score: float


def scenario_of(method_name: str) -> str:
    """Infer the scenario type from a test method name."""
    name = method_name.lower()
    if "boundary" in name or "edge" in name:
        return "boundary"
    if any(key in name for key in ("abnormal", "error", "invalid", "raise", "fail")):
        return "abnormal"
    return "normal"


class _OutcomeRecorder(unittest.TestResult):
    """TestResult that records the pass/fail outcome of each test."""

    def __init__(self) -> None:
        super().__init__()
        self.outcomes: Dict[str, UnitTestOutcome] = {}

    def _record(self, test: unittest.TestCase, passed: bool) -> None:
        test_id = test.id()
        method_name = getattr(test, "_testMethodName", test_id)
        self.outcomes[test_id] = UnitTestOutcome(
            test_id=test_id,
            class_name=type(test).__name__,
            method_name=method_name,
            scenario_type=scenario_of(method_name),
            passed=passed,
        )

    def addSuccess(self, test) -> None:  # noqa: N802
        super().addSuccess(test)
        self._record(test, True)

    def addExpectedFailure(self, test, err) -> None:  # noqa: N802
        super().addExpectedFailure(test, err)
        self._record(test, True)

    def addUnexpectedSuccess(self, test) -> None:  # noqa: N802
        super().addUnexpectedSuccess(test)
        self._record(test, False)

    def addFailure(self, test, err) -> None:  # noqa: N802
        super().addFailure(test, err)
        self._record(test, False)

    def addError(self, test, err) -> None:  # noqa: N802
        super().addError(test, err)
        self._record(test, False)

    def addSkip(self, test, reason) -> None:  # noqa: N802
        super().addSkip(test, reason)
        self._record(test, False)


def discover_tests(tests_dir: Path = TESTS_DIR) -> unittest.TestSuite:
    """Discover unit tests in ``tests_dir``."""
    loader = unittest.TestLoader()
    return loader.discover(
        start_dir=str(tests_dir),
        pattern="test*.py",
        top_level_dir=str(tests_dir),
    )


def collect_outcomes(tests_dir: Path = TESTS_DIR) -> List[UnitTestOutcome]:
    """Run all unit tests silently and return their outcomes."""
    if not tests_dir.is_dir():
        return []
    suite = discover_tests(tests_dir)
    recorder = _OutcomeRecorder()
    suite.run(recorder)
    return list(recorder.outcomes.values())


def _pass_rate_to_score(pass_rate: float) -> float:
    return round(pass_rate * 100.0, 2)


def compute_module_scores(outcomes: List[UnitTestOutcome]) -> List[ModuleScore]:
    """Compute per-module pass rates and scores."""
    scores: List[ModuleScore] = []
    for display_name, module_name, test_class in MODULE_TEST_CLASSES:
        related = [o for o in outcomes if o.class_name == test_class]
        total = len(related)
        passed = sum(1 for o in related if o.passed)
        pass_rate = (passed / total) if total else 0.0

        scenarios: Dict[str, Dict[str, int]] = {}
        for scenario in SCENARIO_TYPES:
            s_items = [o for o in related if o.scenario_type == scenario]
            scenarios[scenario] = {
                "total": len(s_items),
                "passed": sum(1 for o in s_items if o.passed),
            }

        scores.append(
            ModuleScore(
                display_name=display_name,
                module_name=module_name,
                test_class=test_class,
                total_tests=total,
                passed_tests=passed,
                pass_rate=round(pass_rate, 4),
                score=_pass_rate_to_score(pass_rate),
                scenarios=scenarios,
            )
        )
    return scores


def build_report(
    employee_id: Optional[str] = None,
    user_name: Optional[str] = None,
    tests_dir: Path = TESTS_DIR,
    now: Optional[_dt.datetime] = None,
) -> ScoreReport:
    """Run the tests and build a full score report."""
    outcomes = collect_outcomes(tests_dir)
    module_scores = compute_module_scores(outcomes)
    total_score = (
        round(sum(m.score for m in module_scores) / len(module_scores), 2)
        if module_scores
        else 0.0
    )
    platform = get_platform()
    timestamp = (now or _dt.datetime.now()).isoformat(timespec="seconds")
    return ScoreReport(
        platform_name=platform.name,
        platform_version=platform.version,
        employee_id=employee_id,
        user_name=user_name,
        generated_at=timestamp,
        module_scores=module_scores,
        total_tests=sum(m.total_tests for m in module_scores),
        total_passed=sum(m.passed_tests for m in module_scores),
        total_score=total_score,
    )


def format_report(report: ScoreReport) -> str:
    """Render a score report as a human-readable text table."""
    lines = [
        "=" * 78,
        f"{report.platform_name} v{report.platform_version}",
        f"Employee ID : {report.employee_id or '-'}",
        f"Name        : {report.user_name or '-'}",
        f"Generated at: {report.generated_at}",
        "=" * 78,
        f"{'Module':<28}{'Tests':>8}{'Passed':>8}{'Pass %':>10}{'Score':>10}",
        "-" * 78,
    ]
    for m in report.module_scores:
        lines.append(
            f"{m.display_name:<28}{m.total_tests:>8}{m.passed_tests:>8}"
            f"{m.pass_rate * 100:>9.2f}%{m.score:>10.2f}"
        )
    lines.append("-" * 78)
    lines.append(
        f"{'TOTAL':<28}{report.total_tests:>8}{report.total_passed:>8}"
        f"{'':>10}{report.total_score:>10.2f}"
    )
    lines.append("=" * 78)
    lines.append("Scenario breakdown (passed/total):")
    for m in report.module_scores:
        parts = ", ".join(
            f"{name}={m.scenarios[name]['passed']}/{m.scenarios[name]['total']}"
            for name in SCENARIO_TYPES
        )
        lines.append(f"  {m.display_name}: {parts}")
    lines.append("=" * 78)
    return "\n".join(lines)


def write_report(report: ScoreReport, path: Path) -> Path:
    """Write the score report to ``path`` as JSON and return the path."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = asdict(report)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)
    return path


if __name__ == "__main__":
    _report = build_report()
    print(format_report(_report))
