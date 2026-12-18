"""Local scoring: runs unit tests per module and computes pass rates and scores."""

from __future__ import annotations

import io
import json
import re
import sys
import unittest
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Sequence, Tuple, Union

SRC_DIR = Path(__file__).resolve().parent
ROOT_DIR = SRC_DIR.parent
TESTS_DIR = ROOT_DIR / "tests"
REPORTS_DIR = ROOT_DIR / "reports"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

# Mapping of scored module name -> its unit test file inside tests/.
MODULE_TEST_FILES = {
    "utils": "test_utils.py",
}


@dataclass
class ModuleScore:
    module_name: str
    total_tests: int
    passed_tests: int
    pass_rate: float
    score: float
    error_message: str = ""


@dataclass
class ScoreReport:
    total_score: float
    overall_pass_rate: float
    generated_at: str
    module_scores: List[ModuleScore] = field(default_factory=list)
    employee_id: str = ""
    user_name: str = ""


def run_unit_tests(tests_dir: Union[str, Path] = TESTS_DIR, stream=None) -> bool:
    """Run all unit tests in tests_dir. Returns True if every test passed."""
    tests_dir = Path(tests_dir)
    suite = unittest.defaultTestLoader.discover(
        str(tests_dir), pattern="test_*.py", top_level_dir=str(tests_dir)
    )
    runner = unittest.TextTestRunner(stream=stream or sys.stdout, verbosity=2)
    result = runner.run(suite)
    return result.wasSuccessful()


def run_module_tests(module_name: str, tests_dir: Union[str, Path] = TESTS_DIR) -> Tuple[int, int, str]:
    """Run the unit tests of one module.

    Returns (passed_count, total_count, error_message).
    """
    if module_name not in MODULE_TEST_FILES:
        raise KeyError(f"Unknown module: {module_name}")
    tests_dir = Path(tests_dir)
    filename = MODULE_TEST_FILES[module_name]
    path = tests_dir / filename
    if not path.is_file():
        return 0, 0, f"test file not found: {path}"

    suite = unittest.defaultTestLoader.discover(
        str(tests_dir), pattern=filename, top_level_dir=str(tests_dir)
    )
    total = suite.countTestCases()
    if total == 0:
        return 0, 0, "no test cases found"

    result = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(suite)
    failures = list(result.failures) + list(result.errors)
    passed = max(total - len(failures), 0)

    messages = []
    for test, traceback_text in failures:
        lines = [line for line in traceback_text.strip().splitlines() if line.strip()]
        last_line = lines[-1] if lines else "unknown error"
        messages.append(f"{test.id()}: {last_line}")
    return passed, total, "; ".join(messages)


def build_score_report(
    employee_id: str = "",
    user_name: str = "",
    tests_dir: Union[str, Path] = TESTS_DIR,
) -> ScoreReport:
    """Compute per-module scores and the total score."""
    module_scores: List[ModuleScore] = []
    grand_passed = 0
    grand_total = 0

    for module_name in MODULE_TEST_FILES:
        passed, total, error_message = run_module_tests(module_name, tests_dir)
        pass_rate = (passed / total) if total else 0.0
        module_scores.append(
            ModuleScore(
                module_name=module_name,
                total_tests=total,
                passed_tests=passed,
                pass_rate=round(pass_rate, 4),
                score=round(pass_rate * 100.0, 2),
                error_message=error_message,
            )
        )
        grand_passed += passed
        grand_total += total

    overall_pass_rate = (grand_passed / grand_total) if grand_total else 0.0
    total_score = (
        sum(m.score for m in module_scores) / len(module_scores) if module_scores else 0.0
    )
    return ScoreReport(
        total_score=round(total_score, 2),
        overall_pass_rate=round(overall_pass_rate, 4),
        generated_at=datetime.now().isoformat(timespec="seconds"),
        module_scores=module_scores,
        employee_id=employee_id or "",
        user_name=user_name or "",
    )


def format_report(report: ScoreReport) -> str:
    """Render a score report as human-readable text."""
    lines = [
        "=" * 64,
        "Local Score Report",
        f"Generated at: {report.generated_at}",
    ]
    if report.employee_id or report.user_name:
        lines.append(f"Submitter: {report.employee_id} {report.user_name}".rstrip())
    lines.append("-" * 64)
    lines.append(f"{'Module':<20}{'Passed':>8}{'Total':>8}{'Pass%':>12}{'Score':>10}")
    for m in report.module_scores:
        lines.append(
            f"{m.module_name:<20}{m.passed_tests:>8}{m.total_tests:>8}"
            f"{m.pass_rate * 100:>11.2f}%{m.score:>10.2f}"
        )
        if m.error_message:
            lines.append(f"  ! {m.error_message}")
    lines.append("-" * 64)
    lines.append(f"Overall pass rate: {report.overall_pass_rate * 100:.2f}%")
    lines.append(f"Total score: {report.total_score:.2f} / 100")
    lines.append("=" * 64)
    return "\n".join(lines)


def _safe_name(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]", "_", text or "").strip("_")


def save_report(
    report: ScoreReport,
    command_line_arguments: Sequence[str] = (),
    reports_dir: Union[str, Path] = REPORTS_DIR,
) -> Path:
    """Archive a score report (with submitter identity) as JSON. Returns the file path."""
    reports_dir = Path(reports_dir)
    reports_dir.mkdir(parents=True, exist_ok=True)
    now = datetime.now()
    safe_id = _safe_name(report.employee_id) or "anonymous"
    path = reports_dir / f"score_{safe_id}_{now.strftime('%Y%m%d_%H%M%S_%f')}.json"
    payload = {
        "submittedAt": now.isoformat(timespec="seconds"),
        "commandLineArguments": list(command_line_arguments),
        "user": {"employeeId": report.employee_id, "name": report.user_name},
        "report": asdict(report),
    }
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)
    return path


def find_optional_report_path(reports_dir: Union[str, Path] = REPORTS_DIR) -> Optional[Path]:
    """Return the most recently archived report file, or None if none exist."""
    reports_dir = Path(reports_dir)
    if not reports_dir.is_dir():
        return None
    files = sorted(reports_dir.glob("score_*.json"))
    return files[-1] if files else None
