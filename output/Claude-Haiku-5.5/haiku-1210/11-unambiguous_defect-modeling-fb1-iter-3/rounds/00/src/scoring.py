"""Local scoring: runs unit tests per module and computes pass rates and scores."""

from __future__ import annotations

import io
import sys
import unittest
from datetime import datetime
from pathlib import Path
from typing import Iterable, List, Optional

from .models import ModuleScore, ProcessingModule, ScoreReport, Submitter

PROJECT_ROOT = Path(__file__).resolve().parent.parent
TESTS_DIR = PROJECT_ROOT / "tests"

PROCESSING_MODULES: List[ProcessingModule] = [
    ProcessingModule(
        name="utils",
        description="Data processing module (compare, filter, adder, unique, replace, map)",
        test_pattern="test_utils*.py",
    ),
]


def ensure_import_path() -> None:
    """Make sure the project root is importable so tests can import ``src``."""
    root = str(PROJECT_ROOT)
    if root not in sys.path:
        sys.path.insert(0, root)


def _failure_messages(result: unittest.TestResult) -> List[str]:
    messages = []
    for test, traceback_text in list(result.failures) + list(result.errors):
        lines = [line for line in traceback_text.strip().splitlines() if line.strip()]
        last = lines[-1] if lines else "unknown error"
        messages.append(f"{test.id()}: {last}")
    return messages


def run_module_tests(module: ProcessingModule, tests_dir: Path = TESTS_DIR) -> ModuleScore:
    """Run the tests of one module and compute its pass rate and score (0-100)."""
    ensure_import_path()
    if not tests_dir.is_dir():
        return ModuleScore(
            module_name=module.name,
            total_tests=0,
            passed_tests=0,
            pass_rate=0.0,
            score=0.0,
            failures=[f"tests directory not found: {tests_dir}"],
        )

    suite = unittest.TestLoader().discover(
        start_dir=str(tests_dir),
        pattern=module.test_pattern,
        top_level_dir=str(tests_dir),
    )
    runner = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0)
    result = runner.run(suite)

    total = result.testsRun
    failed = len(result.failures) + len(result.errors)
    skipped = len(result.skipped)
    passed = max(total - failed - skipped, 0)
    pass_rate = passed / total if total else 0.0
    return ModuleScore(
        module_name=module.name,
        total_tests=total,
        passed_tests=passed,
        pass_rate=round(pass_rate, 4),
        score=round(pass_rate * 100.0, 2),
        failures=_failure_messages(result),
    )


def compute_score_report(
    submitter: Optional[Submitter] = None,
    modules: Optional[Iterable[ProcessingModule]] = None,
    tests_dir: Path = TESTS_DIR,
) -> ScoreReport:
    """Score every module and compute the total score (mean of module scores)."""
    module_list = list(modules) if modules is not None else list(PROCESSING_MODULES)
    scores = [run_module_tests(module, tests_dir) for module in module_list]
    total = round(sum(s.score for s in scores) / len(scores), 2) if scores else 0.0
    return ScoreReport(
        total_score=total,
        generated_at=datetime.now(),
        module_scores=scores,
        submitter=submitter,
    )


def format_report(report: ScoreReport) -> str:
    """Render a score report as human-readable text."""
    lines = ["=" * 60, "Score Report", "=" * 60]
    if report.submitter is not None:
        lines.append(f"Submitter : {report.submitter.name}")
        lines.append(f"Employee ID: {report.submitter.employee_id}")
    lines.append(f"Generated : {report.generated_at.isoformat(sep=' ', timespec='seconds')}")
    lines.append("-" * 60)
    lines.append(f"{'Module':<16}{'Tests':>8}{'Passed':>8}{'PassRate':>10}{'Score':>10}")
    for s in report.module_scores:
        lines.append(
            f"{s.module_name:<16}{s.total_tests:>8}{s.passed_tests:>8}"
            f"{s.pass_rate * 100:>9.2f}%{s.score:>10.2f}"
        )
    lines.append("-" * 60)
    lines.append(f"Total score: {report.total_score:.2f} / 100")
    failures = [f for s in report.module_scores for f in s.failures]
    if failures:
        lines.append("Details:")
        lines.extend(f"  - {f}" for f in failures)
    lines.append("=" * 60)
    return "\n".join(lines)
