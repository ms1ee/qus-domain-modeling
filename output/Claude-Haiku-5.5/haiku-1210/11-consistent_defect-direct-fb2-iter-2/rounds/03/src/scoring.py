"""Local scoring: runs the unit tests in tests/ and reports per-module pass rates."""

import io
import json
import sys
import unittest
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional


PROJECT_ROOT = Path(__file__).resolve().parent.parent
TESTS_DIR = PROJECT_ROOT / "tests"
REPORTS_DIR = PROJECT_ROOT / "reports"


def _ensure_project_on_path() -> None:
    root = str(PROJECT_ROOT)
    if root not in sys.path:
        sys.path.insert(0, root)


def module_name_for(path: Path) -> str:
    """Map a test file such as tests/test_utils.py to the module name 'utils'."""
    name = path.stem
    if name.startswith("test_"):
        name = name[len("test_"):]
    return name


def discover_test_files(tests_dir: Path = TESTS_DIR) -> List[Path]:
    """Return all test_*.py files in the tests directory, sorted by name."""
    if not tests_dir.is_dir():
        return []
    return sorted(tests_dir.glob("test_*.py"))


def run_test_file(path: Path, tests_dir: Path = TESTS_DIR) -> Dict[str, Any]:
    """Run one test file and return its statistics."""
    loader = unittest.TestLoader()
    suite = loader.discover(
        start_dir=str(tests_dir),
        pattern=path.name,
        top_level_dir=str(tests_dir),
    )
    stream = io.StringIO()
    runner = unittest.TextTestRunner(stream=stream, verbosity=0)
    result = runner.run(suite)

    total = result.testsRun
    failed = len(result.failures) + len(result.errors)
    passed = max(total - failed, 0)
    pass_rate = (passed / total) if total else 0.0
    return {
        "module": module_name_for(path),
        "file": path.name,
        "total": total,
        "passed": passed,
        "failed": failed,
        "pass_rate": round(pass_rate, 4),
        "score": round(pass_rate * 100, 2),
        "details": [
            {"test": str(test), "status": "FAIL"} for test, _ in result.failures
        ] + [
            {"test": str(test), "status": "ERROR"} for test, _ in result.errors
        ],
    }


def run_scoring(
    user_id: str = "anonymous",
    user_name: str = "anonymous",
    archive: bool = True,
    tests_dir: Path = TESTS_DIR,
    reports_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Run all tests, compute module and total scores, and optionally archive the report.

    The total score is the test-weighted pass rate across all modules (0-100).
    """
    _ensure_project_on_path()
    timestamp = datetime.now()

    modules = [run_test_file(path, tests_dir) for path in discover_test_files(tests_dir)]
    total_tests = sum(m["total"] for m in modules)
    total_passed = sum(m["passed"] for m in modules)
    total_score = round(total_passed / total_tests * 100, 2) if total_tests else 0.0

    report: Dict[str, Any] = {
        "user_id": user_id,
        "user_name": user_name,
        "timestamp": timestamp.isoformat(timespec="seconds"),
        "modules": modules,
        "total_tests": total_tests,
        "total_passed": total_passed,
        "total_score": total_score,
    }

    if archive:
        target_dir = reports_dir if reports_dir is not None else REPORTS_DIR
        target_dir.mkdir(parents=True, exist_ok=True)
        safe_id = "".join(c if c.isalnum() or c in "-_" else "_" for c in str(user_id))
        file_name = f"score_{safe_id}_{timestamp.strftime('%Y%m%d_%H%M%S')}.json"
        archive_path = target_dir / file_name
        archive_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        report["archive_path"] = str(archive_path)

    return report


def format_report(report: Dict[str, Any]) -> str:
    """Render a human-readable score report."""
    lines = [
        "=" * 60,
        "Local Score Report",
        "=" * 60,
        f"User ID   : {report['user_id']}",
        f"User Name : {report['user_name']}",
        f"Timestamp : {report['timestamp']}",
        "-" * 60,
        f"{'Module':<20}{'Total':>8}{'Passed':>8}{'Failed':>8}{'Score':>12}",
    ]
    for m in report["modules"]:
        lines.append(
            f"{m['module']:<20}{m['total']:>8}{m['passed']:>8}{m['failed']:>8}{m['score']:>11.2f}%"
        )
    if not report["modules"]:
        lines.append("(no test modules found)")
    lines.append("-" * 60)
    lines.append(
        f"Total: {report['total_passed']}/{report['total_tests']} passed, "
        f"TOTAL SCORE: {report['total_score']:.2f}"
    )

    failing = [d for m in report["modules"] for d in m["details"]]
    if failing:
        lines.append("-" * 60)
        lines.append("Failing tests:")
        for d in failing:
            lines.append(f"  [{d['status']}] {d['test']}")
    if "archive_path" in report:
        lines.append("-" * 60)
        lines.append(f"Report archived to: {report['archive_path']}")
    lines.append("=" * 60)
    return "\n".join(lines)
