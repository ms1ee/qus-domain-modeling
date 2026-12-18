"""Local scoring script.

Runs the unit tests of each functional module found in the ``tests/`` directory,
computes per-module pass rates and scores, and produces a total score report
that can be printed and archived as JSON together with the submitter's identity.
"""

from __future__ import annotations

import io
import json
import sys
import unittest
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

SRC_DIR = Path(__file__).resolve().parent
ROOT_DIR = SRC_DIR.parent
TESTS_DIR = ROOT_DIR / "tests"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

# (module id used in test file name test_<id>.py, human readable name)
MODULES = (
    ("numeric_comparator", "Numeric Comparator"),
    ("conditional_filter", "Conditional Filter"),
    ("dynamic_adder", "Dynamic Adder Generator"),
    ("unique_extractor", "Unique List Extractor"),
    ("recursive_replacer", "Recursive Replacer"),
    ("batch_mapper", "Batch Mapper & Replacer"),
)
TOTAL_POINTS = 100.0


@dataclass
class ModuleScore:
    module_id: str
    module_name: str
    test_file_found: bool
    total_tests: int
    passed_tests: int
    failed_tests: int
    pass_rate: float
    score: float


@dataclass
class ScoreReport:
    report_id: str
    generated_at: str
    submission_id: str
    employee_id: str
    name: str
    module_scores: List[ModuleScore]
    total_score: float

    def to_dict(self) -> dict:
        data = asdict(self)
        return data


def run_module_tests(module_id: str) -> tuple:
    """Run the tests for one module.

    Returns:
        (total_tests, passed_tests, failed_tests, test_file_found)
    """
    pattern = f"test_{module_id}.py"
    if not (TESTS_DIR / pattern).is_file():
        return 0, 0, 0, False

    loader = unittest.TestLoader()
    suite = loader.discover(
        start_dir=str(TESTS_DIR),
        pattern=pattern,
        top_level_dir=str(TESTS_DIR),
    )
    stream = io.StringIO()
    result = unittest.TextTestRunner(stream=stream, verbosity=0).run(suite)

    total = result.testsRun
    failed = len(result.failures) + len(result.errors)
    passed = max(0, total - failed - len(result.skipped))
    return total, passed, failed, True


def score_modules() -> List[ModuleScore]:
    """Compute the score for every functional module."""
    weight = TOTAL_POINTS / len(MODULES)
    scores: List[ModuleScore] = []
    for module_id, module_name in MODULES:
        total, passed, failed, found = run_module_tests(module_id)
        pass_rate = (passed / total) if total else 0.0
        scores.append(
            ModuleScore(
                module_id=module_id,
                module_name=module_name,
                test_file_found=found,
                total_tests=total,
                passed_tests=passed,
                failed_tests=failed,
                pass_rate=round(pass_rate, 4),
                score=round(pass_rate * weight, 2),
            )
        )
    return scores


def run_scoring(employee_id: str = "anonymous", name: str = "anonymous",
                submission_id: Optional[str] = None) -> ScoreReport:
    """Run all module tests and build a score report."""
    module_scores = score_modules()
    total_score = round(sum(m.score for m in module_scores), 2)
    return ScoreReport(
        report_id=uuid.uuid4().hex,
        generated_at=datetime.now(timezone.utc).isoformat(),
        submission_id=submission_id or uuid.uuid4().hex,
        employee_id=employee_id,
        name=name,
        module_scores=module_scores,
        total_score=total_score,
    )


def format_report(report: ScoreReport) -> str:
    """Render a score report as human-readable text."""
    lines = [
        "=" * 72,
        "Local Score Report",
        "=" * 72,
        f"Report ID     : {report.report_id}",
        f"Submission ID : {report.submission_id}",
        f"Employee ID   : {report.employee_id}",
        f"Name          : {report.name}",
        f"Generated At  : {report.generated_at}",
        "-" * 72,
        f"{'Module':<28}{'Tests':>8}{'Passed':>8}{'Failed':>8}{'Rate':>9}{'Score':>9}",
        "-" * 72,
    ]
    for m in report.module_scores:
        label = m.module_name if m.test_file_found else f"{m.module_name} (missing)"
        lines.append(
            f"{label:<28}{m.total_tests:>8}{m.passed_tests:>8}{m.failed_tests:>8}"
            f"{m.pass_rate * 100:>8.1f}%{m.score:>9.2f}"
        )
    lines.append("-" * 72)
    lines.append(f"Total Score: {report.total_score:.2f} / {TOTAL_POINTS:.0f}")
    lines.append("=" * 72)
    return "\n".join(lines)


def write_report(report: ScoreReport, output_dir: Optional[Path] = None) -> Path:
    """Archive the report as JSON and return the file path."""
    target_dir = Path(output_dir) if output_dir else ROOT_DIR / "reports"
    target_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = target_dir / f"score_{report.employee_id}_{timestamp}_{report.report_id[:8]}.json"
    with path.open("w", encoding="utf-8") as fh:
        json.dump(report.to_dict(), fh, ensure_ascii=False, indent=2)
    return path
