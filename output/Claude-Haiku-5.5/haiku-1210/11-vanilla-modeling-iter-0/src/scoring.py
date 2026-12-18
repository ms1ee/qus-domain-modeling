"""Local scoring script.

Runs the unit tests in the tests/ directory module by module, computes the
pass rate and score for each functional module, and produces a total score.
"""

import io
import sys
import unittest
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import List, Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent
TESTS_DIR = PROJECT_ROOT / "tests"
TEST_FILE_PREFIX = "test_"


def ensure_import_paths() -> None:
    """Make the project root and tests directory importable."""
    for path in (PROJECT_ROOT, TESTS_DIR):
        path_str = str(path)
        if path_str not in sys.path:
            sys.path.insert(0, path_str)


@dataclass
class ModuleScore:
    name: str
    tests_run: int = 0
    passed: int = 0
    failed: int = 0
    errors: int = 0
    skipped: int = 0
    pass_rate: float = 0.0
    score: float = 0.0


@dataclass
class ScoreReport:
    total_score: float = 0.0
    generated_at: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))
    modules: List[ModuleScore] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "totalScore": self.total_score,
            "generatedAt": self.generated_at,
            "modules": [asdict(m) for m in self.modules],
        }


class ScoringScript:
    """Computes module pass rates and scores from the unit tests."""

    name = "ScoringScript"
    output_format = "text/json"

    def __init__(
        self,
        tests_dir: Optional[Path] = None,
        project_root: Optional[Path] = None,
        stream=None,
    ) -> None:
        self.tests_dir = Path(tests_dir) if tests_dir is not None else TESTS_DIR
        self.project_root = Path(project_root) if project_root is not None else PROJECT_ROOT
        # Test runner output is captured by default so only the score is shown.
        self.stream = stream if stream is not None else io.StringIO()

    def discover_test_files(self) -> List[str]:
        """Return sorted test module stems (e.g. 'test_utils') in the tests directory."""
        if not self.tests_dir.is_dir():
            return []
        return sorted(p.stem for p in self.tests_dir.glob(f"{TEST_FILE_PREFIX}*.py"))

    @staticmethod
    def module_name_from_test_file(stem: str) -> str:
        """Map a test file stem such as 'test_utils' to the module name 'utils'."""
        if stem.startswith(TEST_FILE_PREFIX):
            return stem[len(TEST_FILE_PREFIX):]
        return stem

    def score_module(self, test_stem: str) -> ModuleScore:
        """Run the tests of one test file and compute its score."""
        ensure_import_paths()
        loader = unittest.TestLoader()
        try:
            suite = loader.loadTestsFromName(test_stem)
        except Exception:
            suite = unittest.TestSuite()

        runner = unittest.TextTestRunner(stream=self.stream, verbosity=0)
        result = runner.run(suite)

        tests_run = result.testsRun
        failed = len(result.failures)
        errors = len(result.errors)
        skipped = len(result.skipped)
        passed = max(tests_run - failed - errors - skipped, 0)
        pass_rate = (passed / tests_run) if tests_run else 0.0
        return ModuleScore(
            name=self.module_name_from_test_file(test_stem),
            tests_run=tests_run,
            passed=passed,
            failed=failed,
            errors=errors,
            skipped=skipped,
            pass_rate=round(pass_rate, 4),
            score=round(pass_rate * 100.0, 2),
        )

    def run(self) -> ScoreReport:
        """Score every module and compute the total score (mean of module scores)."""
        modules = [self.score_module(stem) for stem in self.discover_test_files()]
        total = round(sum(m.score for m in modules) / len(modules), 2) if modules else 0.0
        return ScoreReport(total_score=total, modules=modules)


def format_report(report: ScoreReport) -> str:
    """Render a ScoreReport as human-readable text."""
    lines = [
        "=" * 60,
        f"Score Report generated at {report.generated_at}",
        "=" * 60,
        f"{'Module':<24}{'Tests':>7}{'Passed':>8}{'Failed':>8}{'Errors':>8}{'PassRate':>10}{'Score':>9}",
        "-" * 74,
    ]
    if not report.modules:
        lines.append("No test modules found.")
    for m in report.modules:
        lines.append(
            f"{m.name:<24}{m.tests_run:>7}{m.passed:>8}{m.failed:>8}{m.errors:>8}"
            f"{m.pass_rate * 100:>9.2f}%{m.score:>9.2f}"
        )
    lines.append("-" * 74)
    lines.append(f"Total Score: {report.total_score:.2f} / 100")
    lines.append("=" * 60)
    return "\n".join(lines)
