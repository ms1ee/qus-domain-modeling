"""Local automated test runner and score feedback.

Discovers test_*.py files in the project's tests/ directory, runs each one
as a module, computes pass rates, and produces a report with per-module and
total scores. Reports can be archived as JSON together with the user identity.
"""

import glob
import io
import json
import os
import re
import sys
import time
import unittest
from typing import Any, Dict, List, Optional

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")
RESULTS_DIR = os.path.join(PROJECT_ROOT, "results")


def _ensure_import_paths() -> None:
    """Make src/ and the project root importable for the test modules."""
    for path in (SRC_DIR, PROJECT_ROOT):
        if path not in sys.path:
            sys.path.insert(0, path)


def discover_test_files(tests_dir: str = TESTS_DIR) -> List[str]:
    """Return sorted base names of test_*.py files in tests_dir."""
    if not os.path.isdir(tests_dir):
        return []
    pattern = os.path.join(tests_dir, "test_*.py")
    return sorted(os.path.basename(p) for p in glob.glob(pattern))


def _module_name(file_name: str) -> str:
    stem = os.path.splitext(file_name)[0]
    return re.sub(r"^test_", "", stem)


def run_module_tests(file_name: str, tests_dir: str = TESTS_DIR) -> Dict[str, Any]:
    """Run all tests in one test file and return its statistics."""
    loader = unittest.TestLoader()
    suite = loader.discover(
        start_dir=tests_dir,
        pattern=file_name,
        top_level_dir=tests_dir,
    )
    stream = io.StringIO()
    runner = unittest.TextTestRunner(stream=stream, verbosity=0)
    result = runner.run(suite)

    total = result.testsRun
    failed = len(result.failures) + len(result.errors)
    skipped = len(result.skipped)
    passed = max(total - failed - skipped, 0)
    pass_rate = (passed / total) if total else 0.0

    return {
        "module": _module_name(file_name),
        "file": file_name,
        "total": total,
        "passed": passed,
        "failed": failed,
        "skipped": skipped,
        "pass_rate": round(pass_rate, 4),
        "score": round(pass_rate * 100, 2),
        "output": stream.getvalue(),
    }


def evaluate(
    user_id: Optional[str] = None,
    name: Optional[str] = None,
    tests_dir: str = TESTS_DIR,
) -> Dict[str, Any]:
    """Run every test module and build the full score report."""
    _ensure_import_paths()
    modules = [run_module_tests(f, tests_dir) for f in discover_test_files(tests_dir)]

    total = sum(m["total"] for m in modules)
    passed = sum(m["passed"] for m in modules)
    total_score = round((passed / total) * 100, 2) if total else 0.0

    return {
        "identity": {"user_id": user_id, "name": name},
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "modules": modules,
        "total_tests": total,
        "passed_tests": passed,
        "total_score": total_score,
        "all_passed": total > 0 and passed == total,
    }


def _sanitize(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", value).strip("_") or "anonymous"


def save_report(report: Dict[str, Any], results_dir: str = RESULTS_DIR) -> str:
    """Archive the report as JSON and return the file path."""
    os.makedirs(results_dir, exist_ok=True)
    identity = report.get("identity", {})
    user_part = _sanitize(str(identity.get("user_id") or "anonymous"))
    stamp = time.strftime("%Y%m%d_%H%M%S")
    path = os.path.join(results_dir, f"report_{user_part}_{stamp}.json")
    serializable = json.loads(json.dumps(report, default=str))
    for module in serializable.get("modules", []):
        module.pop("output", None)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(serializable, handle, indent=2, ensure_ascii=False)
    return path


def format_report(report: Dict[str, Any]) -> str:
    """Render the score report as human-readable text."""
    identity = report["identity"]
    lines = [
        "=" * 60,
        "Test Score Report",
        "=" * 60,
        f"User ID : {identity.get('user_id') or '-'}",
        f"Name    : {identity.get('name') or '-'}",
        f"Time    : {report['timestamp']}",
        "-" * 60,
        f"{'Module':<20}{'Total':>8}{'Passed':>8}{'Failed':>8}{'Score':>12}",
        "-" * 60,
    ]
    for m in report["modules"]:
        lines.append(
            f"{m['module']:<20}{m['total']:>8}{m['passed']:>8}"
            f"{m['failed']:>8}{m['score']:>11.2f}"
        )
    if not report["modules"]:
        lines.append("No test modules found.")
    lines.extend([
        "-" * 60,
        f"Total tests : {report['total_tests']}",
        f"Passed      : {report['passed_tests']}",
        f"TOTAL SCORE : {report['total_score']:.2f} / 100",
        "=" * 60,
    ])
    return "\n".join(lines)


def main_score(user_id: Optional[str] = None, name: Optional[str] = None,
               save: bool = True) -> int:
    """Run evaluation, print the report, optionally archive it. Returns exit code."""
    report = evaluate(user_id=user_id, name=name)
    print(format_report(report))
    if save:
        path = save_report(report)
        print(f"Report archived to: {path}")
    return 0 if report["all_passed"] else 1


if __name__ == "__main__":
    sys.exit(main_score())
