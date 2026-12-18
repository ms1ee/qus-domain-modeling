"""Local scoring script.

Runs the unit tests of every functional module, computes pass rates and
per-module / total scores, prints a readable report, and can archive a
submission tagged with the user's identity.
"""

from __future__ import annotations

import io
import json
import re
import unittest
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

SRC_DIR = Path(__file__).resolve().parent
TESTS_DIR = SRC_DIR / "tests"
DEFAULT_ARCHIVE_DIR = SRC_DIR / "submissions"
TOTAL_SCORE = 100.0

# (module display name, unit test file name inside tests/)
MODULES: Sequence[Tuple[str, str]] = (
    ("Numeric Comparator", "test_compare_numbers.py"),
    ("Conditional Filter", "test_filter_data.py"),
    ("Dynamic Adder Generator", "test_create_adder.py"),
    ("Unique List Extractor", "test_extract_unique.py"),
    ("Recursive Replacer", "test_recursive_replace.py"),
    ("Batch Mapper & Replacer", "test_batch_map_replace.py"),
)


@dataclass
class UserIdentity:
    """Identity of the person submitting a result."""

    employee_id: str
    name: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ModuleScore:
    """Score of a single functional module."""

    module_name: str
    test_file: str
    tests_run: int
    passed: int
    failed: int
    pass_rate: float
    score: float
    max_score: float

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ScoreReport:
    """Aggregated score report for all modules."""

    generated_at: datetime
    total_score: float
    module_scores: List[ModuleScore] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "generated_at": self.generated_at.isoformat(timespec="seconds"),
            "total_score": self.total_score,
            "module_scores": [m.to_dict() for m in self.module_scores],
        }


@dataclass
class Submission:
    """An archived scoring run, optionally tagged with a user identity."""

    timestamp: datetime
    archive_path: str
    identity: Optional[UserIdentity]
    report: ScoreReport


def _load_suite(pattern: str) -> unittest.TestSuite:
    """Discover the test file matching pattern inside TESTS_DIR."""
    if not TESTS_DIR.is_dir():
        return unittest.TestSuite()
    loader = unittest.TestLoader()
    return loader.discover(
        start_dir=str(TESTS_DIR),
        pattern=pattern,
        top_level_dir=str(TESTS_DIR),
    )


def _run_suite(suite: unittest.TestSuite) -> unittest.TestResult:
    """Run a suite silently and return the result object."""
    stream = io.StringIO()
    runner = unittest.TextTestRunner(stream=stream, verbosity=0)
    return runner.run(suite)


def evaluate_module(module_name: str, test_file: str, max_score: float) -> ModuleScore:
    """Run the tests for one module and compute its score.

    pass_rate = passed / tests_run (0 if no tests were found).
    score = pass_rate * max_score.
    """
    result = _run_suite(_load_suite(test_file))
    tests_run = result.testsRun
    failed = len(result.failures) + len(result.errors)
    skipped = len(result.skipped)
    passed = max(tests_run - failed - skipped, 0)
    pass_rate = passed / tests_run if tests_run else 0.0
    score = round(pass_rate * max_score, 2)
    return ModuleScore(
        module_name=module_name,
        test_file=test_file,
        tests_run=tests_run,
        passed=passed,
        failed=failed,
        pass_rate=round(pass_rate, 4),
        score=score,
        max_score=round(max_score, 2),
    )


def generate_report(modules: Sequence[Tuple[str, str]] = MODULES) -> ScoreReport:
    """Run every module's tests and build a ScoreReport."""
    max_score = TOTAL_SCORE / len(modules)
    module_scores = [
        evaluate_module(name, test_file, max_score) for name, test_file in modules
    ]
    total = round(sum(m.score for m in module_scores), 2)
    return ScoreReport(
        generated_at=datetime.now(),
        total_score=total,
        module_scores=module_scores,
    )


def format_report(report: ScoreReport) -> str:
    """Return a human-readable text version of the report."""
    lines = [
        "=" * 72,
        "Local Score Report",
        f"Generated at : {report.generated_at:%Y-%m-%d %H:%M:%S}",
        "=" * 72,
        f"{'Module':<28}{'Tests':>6}{'Passed':>8}{'Failed':>8}{'Pass%':>8}{'Score':>9}",
        "-" * 72,
    ]
    for m in report.module_scores:
        lines.append(
            f"{m.module_name:<28}{m.tests_run:>6}{m.passed:>8}{m.failed:>8}"
            f"{m.pass_rate * 100:>7.1f}%{m.score:>9.2f}"
        )
    lines.append("-" * 72)
    lines.append(f"{'TOTAL SCORE':<62}{report.total_score:>10.2f}")
    lines.append("=" * 72)
    return "\n".join(lines)


def _safe_component(value: str) -> str:
    """Make a string safe for use as a directory name component."""
    return re.sub(r"[^A-Za-z0-9_-]", "_", value)


def archive_submission(
    report: ScoreReport,
    identity: Optional[UserIdentity] = None,
    archive_dir: Optional[Path] = None,
) -> Submission:
    """Archive a score report under archive_dir/<timestamp>_<employeeId>/.

    Writes score_report.json (identity + report) and score_report.txt.
    """
    archive_root = Path(archive_dir) if archive_dir else DEFAULT_ARCHIVE_DIR
    timestamp = datetime.now()
    employee_part = _safe_component(identity.employee_id) if identity else "anonymous"
    folder = archive_root / f"{timestamp:%Y%m%d_%H%M%S}_{employee_part}"
    folder.mkdir(parents=True, exist_ok=True)

    payload = {
        "identity": identity.to_dict() if identity else None,
        "report": report.to_dict(),
    }
    (folder / "score_report.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (folder / "score_report.txt").write_text(
        format_report(report) + "\n", encoding="utf-8"
    )
    return Submission(
        timestamp=timestamp,
        archive_path=str(folder),
        identity=identity,
        report=report,
    )


def run_all_tests(verbosity: int = 2) -> bool:
    """Run every test file in the tests directory. Returns True if all passed."""
    if not TESTS_DIR.is_dir():
        print(f"No tests directory found at {TESTS_DIR}")
        return False
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=str(TESTS_DIR), top_level_dir=str(TESTS_DIR))
    runner = unittest.TextTestRunner(verbosity=verbosity)
    result = runner.run(suite)
    return result.wasSuccessful()
