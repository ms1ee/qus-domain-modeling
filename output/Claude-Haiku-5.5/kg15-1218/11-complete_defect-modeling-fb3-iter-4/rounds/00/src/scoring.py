"""Local scoring: runs the unit test suite and computes module pass rates and a total score."""

import json
import os
import sys
import unittest
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import List, Tuple

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")
EXPECTED_MODULES = ("utils",)
OUTPUT_FORMATS = ("text", "json")


@dataclass
class UnitTestResult:
    """Outcome of a single unit test."""

    testName: str
    scenarioType: str
    passed: bool
    moduleName: str = "unknown"


@dataclass
class Module:
    """Pass statistics for one functional module."""

    moduleName: str
    passRate: float = 0.0
    totalTests: int = 0
    passedTests: int = 0


@dataclass
class ScoreReport:
    """Aggregated scoring result."""

    totalScore: float
    generatedAt: datetime
    outputFormat: str
    modules: List[Module] = field(default_factory=list)
    tests: List[UnitTestResult] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "totalScore": self.totalScore,
            "generatedAt": self.generatedAt.isoformat(),
            "outputFormat": self.outputFormat,
            "modules": [asdict(m) for m in self.modules],
            "tests": [asdict(t) for t in self.tests],
        }

    def to_text(self) -> str:
        lines = [
            "Local Score Report",
            f"Generated at: {self.generatedAt.isoformat()}",
            "",
            f"{'Module':<20}{'Passed':>8}{'Total':>8}{'PassRate':>10}",
        ]
        for m in self.modules:
            lines.append(
                f"{m.moduleName:<20}{m.passedTests:>8}{m.totalTests:>8}{m.passRate * 100:>9.2f}%"
            )
        failed = [t for t in self.tests if not t.passed]
        if failed:
            lines.append("")
            lines.append("Failed tests:")
            for t in failed:
                lines.append(f"  - {t.testName} [{t.scenarioType}]")
        lines.append("")
        lines.append(f"Total Score: {self.totalScore:.2f} / 100")
        return "\n".join(lines)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, ensure_ascii=False)

    def render(self) -> str:
        if self.outputFormat == "json":
            return self.to_json()
        return self.to_text()


def classify_scenario(test_name: str) -> str:
    """Classify a test by its method name as normal, abnormal or boundary."""
    lowered = test_name.lower()
    if "boundary" in lowered or "edge" in lowered:
        return "boundary"
    if any(key in lowered for key in ("abnormal", "error", "invalid", "exception", "fail")):
        return "abnormal"
    return "normal"


def _module_name(test_id: str) -> str:
    """Derive the module name from a test id such as 'test_utils.TestX.test_y'."""
    parts = test_id.split(".")
    for part in reversed(parts[:-2]):
        if part.startswith("test_"):
            return part[len("test_"):]
    return "unknown"


class _CollectingResult(unittest.TestResult):
    """TestResult that records a pass/fail outcome for every test."""

    def __init__(self) -> None:
        super().__init__()
        self.outcomes: List[Tuple[str, bool]] = []

    def _record(self, test, passed: bool) -> None:
        self.outcomes.append((test.id(), passed))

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

    def addExpectedFailure(self, test, err) -> None:
        super().addExpectedFailure(test, err)
        self._record(test, True)

    def addUnexpectedSuccess(self, test) -> None:
        super().addUnexpectedSuccess(test)
        self._record(test, False)


def run_unit_tests(tests_dir: str = DEFAULT_TESTS_DIR) -> List[UnitTestResult]:
    """Discover and run the unit tests in tests_dir, returning per-test outcomes."""
    if not os.path.isdir(tests_dir):
        return []
    for path in (PROJECT_ROOT, tests_dir):
        if path not in sys.path:
            sys.path.insert(0, path)
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=tests_dir, top_level_dir=tests_dir)
    result = _CollectingResult()
    suite.run(result)
    return [
        UnitTestResult(
            testName=test_id,
            scenarioType=classify_scenario(test_id.split(".")[-1]),
            passed=passed,
            moduleName=_module_name(test_id),
        )
        for test_id, passed in result.outcomes
    ]


def compute_modules(results: List[UnitTestResult]) -> List[Module]:
    """Group test results by module and compute pass rates.

    Expected modules are always listed, even when they have no tests (rate 0.0).
    """
    names = list(EXPECTED_MODULES)
    for r in results:
        if r.moduleName not in names:
            names.append(r.moduleName)
    modules: List[Module] = []
    for name in names:
        module_results = [r for r in results if r.moduleName == name]
        total = len(module_results)
        passed = sum(1 for r in module_results if r.passed)
        rate = round(passed / total, 4) if total else 0.0
        modules.append(Module(moduleName=name, passRate=rate, totalTests=total, passedTests=passed))
    return modules


def compute_total_score(modules: List[Module]) -> float:
    """Total score on a 0-100 scale: percentage of all tests that passed."""
    total = sum(m.totalTests for m in modules)
    passed = sum(m.passedTests for m in modules)
    if total == 0:
        return 0.0
    return round(100.0 * passed / total, 2)


def build_report(tests_dir: str = DEFAULT_TESTS_DIR, output_format: str = "text") -> ScoreReport:
    """Run the tests and build a ScoreReport."""
    if output_format not in OUTPUT_FORMATS:
        raise ValueError(f"output_format must be one of {OUTPUT_FORMATS}")
    results = run_unit_tests(tests_dir)
    modules = compute_modules(results)
    return ScoreReport(
        totalScore=compute_total_score(modules),
        generatedAt=datetime.now(timezone.utc),
        outputFormat=output_format,
        modules=modules,
        tests=results,
    )
