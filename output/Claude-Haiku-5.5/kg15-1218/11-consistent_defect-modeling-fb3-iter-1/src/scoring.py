"""Local scoring: runs per-module unit tests, computes pass rates and writes reports."""

from __future__ import annotations

import io
import json
import sys
import unittest
import uuid
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from src.config import DEFAULT_REPORT_DIR, PROJECT_ROOT, TESTS_DIR
from src.models import ModuleScore, ScoreReport, Submission, User

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def discover_test_files() -> list[Path]:
    """Return sorted test files tests/test_*.py (one per functional module)."""
    if not TESTS_DIR.is_dir():
        return []
    return sorted(TESTS_DIR.glob("test_*.py"))


def module_name_from_file(test_file: Path) -> str:
    """Map tests/test_<module>.py to the module name <module>."""
    stem = test_file.stem
    return stem[len("test_"):] if stem.startswith("test_") else stem


def run_unit_tests(verbosity: int = 2) -> bool:
    """Run all unit tests under tests/. Returns True if all passed."""
    if not TESTS_DIR.is_dir():
        print(f"Test directory not found: {TESTS_DIR}")
        return False
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=str(TESTS_DIR), top_level_dir=str(TESTS_DIR))
    runner = unittest.TextTestRunner(verbosity=verbosity)
    result = runner.run(suite)
    return result.wasSuccessful()


def run_module_tests(test_file: Path) -> ModuleScore:
    """Run the tests of one module silently and compute its pass rate and score."""
    loader = unittest.TestLoader()
    suite = loader.discover(
        start_dir=str(TESTS_DIR),
        pattern=test_file.name,
        top_level_dir=str(TESTS_DIR),
    )
    stream = io.StringIO()
    runner = unittest.TextTestRunner(stream=stream, verbosity=0)
    result = runner.run(suite)

    total = result.testsRun
    failed = len(result.failures) + len(result.errors)
    skipped = len(result.skipped)
    passed = max(total - failed - skipped, 0)
    pass_rate = passed / total if total else 0.0

    return ModuleScore(
        module_name=module_name_from_file(test_file),
        total_tests=total,
        passed_tests=passed,
        pass_rate=round(pass_rate, 4),
        score=round(pass_rate * 100.0, 2),
    )


def compute_module_scores() -> list[ModuleScore]:
    """Compute a ModuleScore for every test file found."""
    return [run_module_tests(test_file) for test_file in discover_test_files()]


def build_report(user: User, module_scores: list[ModuleScore]) -> ScoreReport:
    """Build a score report with equal-weight total score across modules."""
    now = datetime.now()
    if module_scores:
        total = round(sum(m.score for m in module_scores) / len(module_scores), 2)
    else:
        total = 0.0
    submission = Submission(
        submission_id=uuid.uuid4().hex[:12],
        submitted_at=now,
        user=user,
    )
    return ScoreReport(
        generated_at=now,
        total_score=total,
        output_format="json",
        submission=submission,
        module_scores=list(module_scores),
    )


def report_to_dict(report: ScoreReport) -> dict:
    """Convert a ScoreReport to a JSON-serializable dictionary."""
    submission = report.submission
    return {
        "generatedAt": report.generated_at.isoformat(timespec="seconds"),
        "totalScore": report.total_score,
        "outputFormat": report.output_format,
        "submission": (
            {
                "submissionId": submission.submission_id,
                "submittedAt": submission.submitted_at.isoformat(timespec="seconds"),
                "user": {
                    "employeeId": submission.user.employee_id,
                    "name": submission.user.name,
                },
            }
            if submission
            else None
        ),
        "moduleScores": [asdict(m) for m in report.module_scores],
    }


def save_report(report: ScoreReport, report_dir: Path | str = DEFAULT_REPORT_DIR) -> Path:
    """Write the report as JSON into report_dir and return the file path."""
    report_dir = Path(report_dir)
    report_dir.mkdir(parents=True, exist_ok=True)
    submission_id = report.submission.submission_id if report.submission else "anonymous"
    path = report_dir / f"score_report_{submission_id}.json"
    path.write_text(
        json.dumps(report_to_dict(report), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return path


def format_report_text(report: ScoreReport) -> str:
    """Return a human-readable summary of the score report."""
    lines = []
    lines.append("=" * 60)
    lines.append("Score Report")
    lines.append("=" * 60)
    if report.submission:
        user = report.submission.user
        lines.append(f"Employee ID : {user.employee_id}")
        lines.append(f"Name        : {user.name}")
        lines.append(f"Submission  : {report.submission.submission_id}")
    lines.append(f"Generated at: {report.generated_at.isoformat(timespec='seconds')}")
    lines.append("-" * 60)
    lines.append(f"{'Module':<24}{'Passed':>10}{'Total':>10}{'Pass Rate':>12}{'Score':>10}")
    for m in report.module_scores:
        lines.append(
            f"{m.module_name:<24}{m.passed_tests:>10}{m.total_tests:>10}"
            f"{m.pass_rate * 100:>11.2f}%{m.score:>10.2f}"
        )
    lines.append("-" * 60)
    lines.append(f"Total score : {report.total_score:.2f} / 100")
    lines.append("=" * 60)
    return "\n".join(lines)


def run_scoring(user: User, report_dir: Path | str = DEFAULT_REPORT_DIR) -> tuple[ScoreReport, Path]:
    """Run per-module tests, build and archive the score report."""
    module_scores = compute_module_scores()
    report = build_report(user, module_scores)
    path = save_report(report, report_dir)
    return report, path
