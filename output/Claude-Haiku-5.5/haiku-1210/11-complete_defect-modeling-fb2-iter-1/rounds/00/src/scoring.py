"""Local scoring: runs the unit tests of each module and computes scores.

Each ``tests/test_<module>.py`` file is treated as one module. A module's
pass rate is passed/total tests, its score is pass_rate * 100, and the total
score is the mean of all module scores.
"""

import importlib.util
import json
import sys
import unittest
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Union

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = PROJECT_ROOT / "src"
TESTS_DIR = PROJECT_ROOT / "tests"

SUPPORTED_FORMATS = ("text", "json")


@dataclass
class ModuleScore:
    module: str
    total: int
    passed: int
    failed: int
    skipped: int
    passRate: float
    score: float


@dataclass
class ScoreReport:
    module_scores: List[ModuleScore]
    totalScore: float
    generatedAt: str
    outputFormat: str = "text"

    def to_dict(self) -> dict:
        return {
            "totalScore": self.totalScore,
            "generatedAt": self.generatedAt,
            "outputFormat": self.outputFormat,
            "modules": [asdict(m) for m in self.module_scores],
        }


def ensure_import_paths() -> None:
    """Make the project root and src/ importable for tests."""
    for path in (PROJECT_ROOT, SRC_DIR):
        text = str(path)
        if text not in sys.path:
            sys.path.insert(0, text)


def discover_test_files(tests_dir: Optional[Union[str, Path]] = None) -> List[Path]:
    """Return the sorted list of ``test_*.py`` files in ``tests_dir``."""
    directory = Path(tests_dir) if tests_dir is not None else TESTS_DIR
    if not directory.is_dir():
        return []
    return sorted(p for p in directory.glob("test_*.py") if p.is_file())


def module_name_for(path: Path) -> str:
    stem = path.stem
    return stem[len("test_"):] if stem.startswith("test_") else stem


def _load_module(path: Path):
    spec = importlib.util.spec_from_file_location(f"_score_{path.stem}", str(path))
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load test file {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def score_test_file(path: Path) -> ModuleScore:
    """Run all tests in one test file and compute its module score."""
    name = module_name_for(path)
    try:
        module = _load_module(path)
        suite = unittest.defaultTestLoader.loadTestsFromModule(module)
    except Exception:
        # A test file that cannot be imported counts as a single failure.
        return ModuleScore(name, 1, 0, 1, 0, 0.0, 0.0)

    result = unittest.TestResult()
    suite.run(result)

    total = result.testsRun
    skipped = len(result.skipped)
    failed = len(result.failures) + len(result.errors) + len(result.unexpectedSuccesses)
    passed = max(total - failed - skipped, 0)
    rate = passed / total if total else 0.0
    return ModuleScore(
        module=name,
        total=total,
        passed=passed,
        failed=failed,
        skipped=skipped,
        passRate=round(rate, 4),
        score=round(rate * 100, 2),
    )


def run_scoring(tests_dir: Optional[Union[str, Path]] = None, output_format: str = "text") -> ScoreReport:
    """Run all module tests and build a ScoreReport."""
    if output_format not in SUPPORTED_FORMATS:
        raise ValueError(f"output_format must be one of {SUPPORTED_FORMATS}")
    ensure_import_paths()
    files = discover_test_files(tests_dir)
    module_scores = [score_test_file(f) for f in files]
    total = round(sum(m.score for m in module_scores) / len(module_scores), 2) if module_scores else 0.0
    return ScoreReport(
        module_scores=module_scores,
        totalScore=total,
        generatedAt=datetime.now().isoformat(timespec="seconds"),
        outputFormat=output_format,
    )


def format_report(report: ScoreReport, output_format: Optional[str] = None) -> str:
    """Render a ScoreReport as text or JSON."""
    fmt = output_format or report.outputFormat
    if fmt == "json":
        return json.dumps(report.to_dict(), indent=2, ensure_ascii=False)

    header = f"{'Module':<20}{'Total':>7}{'Passed':>8}{'Failed':>8}{'Skipped':>9}{'PassRate':>10}{'Score':>9}"
    lines = [
        "=" * len(header),
        "Local Score Report",
        f"Generated at: {report.generatedAt}",
        "=" * len(header),
        header,
        "-" * len(header),
    ]
    for m in report.module_scores:
        lines.append(
            f"{m.module:<20}{m.total:>7}{m.passed:>8}{m.failed:>8}{m.skipped:>9}"
            f"{m.passRate * 100:>9.2f}%{m.score:>9.2f}"
        )
    if not report.module_scores:
        lines.append("(no test modules found)")
    lines.append("-" * len(header))
    lines.append(f"Total score: {report.totalScore:.2f} / 100")
    return "\n".join(lines)
