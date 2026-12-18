"""Local scoring script.

Runs the unit tests in the ``tests/`` directory, counts passes per test module,
and produces a score report with per-module pass rates and an overall score.
"""

import datetime as _dt
import importlib.util
import io
import os
import sys
import unittest
from dataclasses import dataclass, field

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")
SCORING_NAME = "local_scoring"
SCORING_VERSION = "1.0.0"


def _ensure_import_path(path):
    """Make sure the project root is importable (so ``src`` can be imported by tests)."""
    if path not in sys.path:
        sys.path.insert(0, path)


@dataclass
class ModuleScore:
    """Test results for a single functional test module."""

    moduleId: str
    name: str
    testsRun: int = 0
    passed: int = 0
    failed: int = 0
    skipped: int = 0
    error: str = ""

    @property
    def passRate(self) -> float:
        if self.testsRun == 0:
            return 0.0
        return self.passed / self.testsRun

    def to_dict(self) -> dict:
        return {
            "moduleId": self.moduleId,
            "name": self.name,
            "testsRun": self.testsRun,
            "passed": self.passed,
            "failed": self.failed,
            "skipped": self.skipped,
            "passRate": round(self.passRate, 4),
            "error": self.error,
        }


@dataclass
class ScoreReport:
    """Aggregated score report.

    passRate is the fraction of executed test cases that passed (0.0-1.0).
    totalScore is passRate expressed on a 0-100 scale.
    """

    passRate: float
    totalScore: float
    generatedAt: _dt.datetime
    modules: list = field(default_factory=list)
    scoringName: str = SCORING_NAME
    scoringVersion: str = SCORING_VERSION

    def to_dict(self) -> dict:
        return {
            "scoringName": self.scoringName,
            "scoringVersion": self.scoringVersion,
            "passRate": self.passRate,
            "totalScore": self.totalScore,
            "generatedAt": self.generatedAt.isoformat(),
            "modules": [m.to_dict() for m in self.modules],
        }


class ScoringScript:
    """Automatically scores the team's implementation via the unit tests."""

    def __init__(self, tests_dir: str = DEFAULT_TESTS_DIR, project_root: str = PROJECT_ROOT):
        self.name = SCORING_NAME
        self.version = SCORING_VERSION
        self.tests_dir = tests_dir
        self.project_root = project_root

    def discover_test_files(self) -> list:
        """Return sorted paths of test_*.py files inside the tests directory."""
        if not os.path.isdir(self.tests_dir):
            return []
        names = sorted(
            name
            for name in os.listdir(self.tests_dir)
            if name.startswith("test_") and name.endswith(".py")
        )
        return [os.path.join(self.tests_dir, name) for name in names]

    def score_module(self, path: str) -> ModuleScore:
        """Run one test module and collect its pass/fail statistics."""
        stem = os.path.splitext(os.path.basename(path))[0]
        module_score = ModuleScore(moduleId=stem, name=stem)
        try:
            spec = importlib.util.spec_from_file_location(f"_scored_{stem}", path)
            if spec is None or spec.loader is None:
                raise ImportError(f"cannot load test module from {path}")
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
        except Exception as exc:  # the whole module counts as one failed case
            module_score.testsRun = 1
            module_score.failed = 1
            module_score.error = f"import failed: {exc}"
            return module_score

        suite = unittest.defaultTestLoader.loadTestsFromModule(module)
        result = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(suite)
        failed = len(result.failures) + len(result.errors)
        skipped = len(result.skipped)
        module_score.testsRun = result.testsRun
        module_score.failed = failed
        module_score.skipped = skipped
        module_score.passed = max(result.testsRun - failed - skipped, 0)
        return module_score

    def score(self, generated_at: _dt.datetime = None) -> ScoreReport:
        """Run all test modules and build the score report."""
        _ensure_import_path(self.project_root)
        modules = [self.score_module(path) for path in self.discover_test_files()]
        total_run = sum(m.testsRun for m in modules)
        total_passed = sum(m.passed for m in modules)
        pass_rate = total_passed / total_run if total_run else 0.0
        return ScoreReport(
            passRate=round(pass_rate, 4),
            totalScore=round(pass_rate * 100, 2),
            generatedAt=generated_at or _dt.datetime.now(),
            modules=modules,
        )


def format_report(report: ScoreReport) -> str:
    """Render a score report as human-readable text."""
    lines = [
        f"Scoring script : {report.scoringName} v{report.scoringVersion}",
        f"Generated at   : {report.generatedAt.isoformat(timespec='seconds')}",
        "",
        f"{'Module':<32}{'Run':>6}{'Pass':>6}{'Fail':>6}{'Skip':>6}{'Rate':>9}",
        "-" * 65,
    ]
    if not report.modules:
        lines.append("(no test modules found)")
    for m in report.modules:
        lines.append(
            f"{m.name:<32}{m.testsRun:>6}{m.passed:>6}{m.failed:>6}{m.skipped:>6}"
            f"{m.passRate * 100:>8.2f}%"
        )
        if m.error:
            lines.append(f"    ! {m.error}")
    lines.append("-" * 65)
    lines.append(f"Pass rate      : {report.passRate * 100:.2f}%")
    lines.append(f"Total score    : {report.totalScore:.2f} / 100")
    return "\n".join(lines)


def run_test_suite(tests_dir: str = DEFAULT_TESTS_DIR,
                   project_root: str = PROJECT_ROOT,
                   verbosity: int = 2) -> unittest.TestResult:
    """Discover and run all unit tests with the standard unittest runner.

    Raises:
        FileNotFoundError: if tests_dir does not exist.
    """
    if not os.path.isdir(tests_dir):
        raise FileNotFoundError(f"tests directory not found: {tests_dir}")
    _ensure_import_path(project_root)
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=tests_dir, pattern="test_*.py", top_level_dir=tests_dir)
    runner = unittest.TextTestRunner(verbosity=verbosity)
    return runner.run(suite)
