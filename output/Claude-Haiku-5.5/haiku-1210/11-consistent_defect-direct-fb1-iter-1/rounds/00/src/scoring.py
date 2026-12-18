"""Local automated test execution and score reporting."""

import datetime
import io
import json
import os
import re
import unittest
from typing import Any, Dict, List, Optional, Tuple

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS_DIR = os.path.join(ROOT_DIR, "tests")
REPORTS_DIR = os.path.join(ROOT_DIR, "reports")


def _module_name(filename: str) -> str:
    """Convert a test file name such as ``test_utils.py`` to ``utils``."""
    base = filename[:-3] if filename.endswith(".py") else filename
    if base.startswith("test_"):
        base = base[len("test_"):]
    return base


def discover_test_files(tests_dir: str = TESTS_DIR) -> List[str]:
    """Return sorted names of test files in ``tests_dir``."""
    if not os.path.isdir(tests_dir):
        return []
    return sorted(
        name
        for name in os.listdir(tests_dir)
        if name.startswith("test_") and name.endswith(".py")
    )


def run_tests(verbosity: int = 2, tests_dir: str = TESTS_DIR) -> bool:
    """Run all unit tests with verbose output. Returns True if all pass."""
    if not os.path.isdir(tests_dir):
        print(f"Tests directory not found: {tests_dir}")
        return False
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=tests_dir, pattern="test_*.py", top_level_dir=tests_dir)
    result = unittest.TextTestRunner(verbosity=verbosity).run(suite)
    return result.wasSuccessful()


def evaluate(tests_dir: str = TESTS_DIR) -> Dict[str, Any]:
    """Run each test module separately and compute pass rates and scores."""
    modules: Dict[str, Dict[str, Any]] = {}
    loader = unittest.TestLoader()

    for filename in discover_test_files(tests_dir):
        suite = loader.discover(start_dir=tests_dir, pattern=filename, top_level_dir=tests_dir)
        result = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(suite)
        total = result.testsRun
        failed = len(result.failures) + len(result.errors)
        passed = max(total - failed, 0)
        score = round(passed / total * 100, 2) if total else 0.0
        modules[_module_name(filename)] = {
            "file": filename,
            "total": total,
            "passed": passed,
            "failed": failed,
            "score": score,
        }

    total_score = (
        round(sum(m["score"] for m in modules.values()) / len(modules), 2) if modules else 0.0
    )
    all_total = sum(m["total"] for m in modules.values())
    all_passed = sum(m["passed"] for m in modules.values())
    return {
        "modules": modules,
        "total_tests": all_total,
        "passed_tests": all_passed,
        "total_score": total_score,
    }


def _safe_identity(user_id: Optional[str]) -> str:
    if not user_id:
        return "anonymous"
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "_", user_id).strip("_")
    return cleaned or "anonymous"


def build_report(user_id: Optional[str], name: Optional[str], tests_dir: str = TESTS_DIR) -> Dict[str, Any]:
    """Build a full score report including identity and timestamp."""
    evaluation = evaluate(tests_dir)
    now = datetime.datetime.now()
    report = {
        "user_id": user_id,
        "name": name,
        "timestamp": now.isoformat(timespec="seconds"),
    }
    report.update(evaluation)
    return report


def write_report(report: Dict[str, Any], reports_dir: str = REPORTS_DIR) -> str:
    """Archive the report as JSON under ``reports_dir``. Returns the file path."""
    os.makedirs(reports_dir, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"score_{_safe_identity(report.get('user_id'))}_{stamp}.json"
    path = os.path.join(reports_dir, filename)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2, ensure_ascii=False)
    return path


def format_report(report: Dict[str, Any]) -> str:
    """Return a human-readable score table."""
    lines = []
    lines.append("=" * 60)
    lines.append("Local Score Report")
    lines.append(f"User ID   : {report.get('user_id') or '-'}")
    lines.append(f"Name      : {report.get('name') or '-'}")
    lines.append(f"Timestamp : {report.get('timestamp')}")
    lines.append("-" * 60)
    lines.append(f"{'Module':<20}{'Total':>8}{'Passed':>8}{'Failed':>8}{'Score':>10}")
    for module, info in report.get("modules", {}).items():
        lines.append(
            f"{module:<20}{info['total']:>8}{info['passed']:>8}"
            f"{info['failed']:>8}{info['score']:>9.2f}%"
        )
    if not report.get("modules"):
        lines.append("No test modules found.")
    lines.append("-" * 60)
    lines.append(
        f"Total: {report.get('passed_tests', 0)}/{report.get('total_tests', 0)} passed"
        f" | Total score: {report.get('total_score', 0.0):.2f}"
    )
    lines.append("=" * 60)
    return "\n".join(lines)


def generate_score(
    user_id: Optional[str] = None,
    name: Optional[str] = None,
    tests_dir: str = TESTS_DIR,
    reports_dir: str = REPORTS_DIR,
) -> Tuple[Dict[str, Any], str]:
    """Evaluate tests, archive the report, and return (report, report_path)."""
    report = build_report(user_id, name, tests_dir)
    path = write_report(report, reports_dir)
    return report, path
