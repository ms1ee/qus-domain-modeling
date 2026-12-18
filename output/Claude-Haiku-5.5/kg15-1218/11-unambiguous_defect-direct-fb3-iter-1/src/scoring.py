"""Local scoring script.

Discovers test modules in the project's tests/ directory, runs them, and
computes per-module pass rates and an overall score.
"""

import io
import json
import os
import sys
import time
import unittest
from typing import Dict, List, Optional

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")


def _ensure_import_path() -> None:
    """Make sure the project root (for `src` imports) is importable."""
    if PROJECT_ROOT not in sys.path:
        sys.path.insert(0, PROJECT_ROOT)


def discover_test_files(tests_dir: str = TESTS_DIR) -> List[str]:
    """Return sorted names of test_*.py files in tests_dir."""
    if not os.path.isdir(tests_dir):
        return []
    return sorted(
        name
        for name in os.listdir(tests_dir)
        if name.startswith("test_") and name.endswith(".py")
    )


def run_module_tests(file_name: str, tests_dir: str = TESTS_DIR) -> Dict:
    """Run tests from a single test file and return a summary dict."""
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=tests_dir, pattern=file_name, top_level_dir=tests_dir)
    stream = io.StringIO()
    runner = unittest.TextTestRunner(stream=stream, verbosity=0)
    started = time.time()
    result = runner.run(suite)
    elapsed = time.time() - started

    total = result.testsRun
    failed_ids = {test.id() for test, _ in result.failures} | {test.id() for test, _ in result.errors}
    skipped_ids = {test.id() for test, _ in result.skipped}
    failed = len(failed_ids)
    skipped = len(skipped_ids)
    passed = max(total - failed - skipped, 0)
    pass_rate = (passed / total) if total else 0.0

    return {
        "module": file_name[len("test_"):-len(".py")],
        "file": file_name,
        "total": total,
        "passed": passed,
        "failed": failed,
        "skipped": skipped,
        "pass_rate": round(pass_rate, 4),
        "score": round(pass_rate * 100, 2),
        "elapsed_seconds": round(elapsed, 3),
    }


def compute_score(tests_dir: str = TESTS_DIR) -> Dict:
    """Run all test modules and compute the overall score.

    The total score is the mean of the per-module scores (each module weighted equally).
    """
    _ensure_import_path()
    modules = [run_module_tests(name, tests_dir) for name in discover_test_files(tests_dir)]
    if modules:
        total_score = round(sum(m["score"] for m in modules) / len(modules), 2)
    else:
        total_score = 0.0
    return {
        "modules": modules,
        "total_tests": sum(m["total"] for m in modules),
        "total_passed": sum(m["passed"] for m in modules),
        "total_score": total_score,
    }


def format_report(report: Dict, user_id: Optional[str] = None, name: Optional[str] = None) -> str:
    """Build a human-readable text report."""
    lines = ["=" * 60, "Local Score Report", "=" * 60]
    if user_id or name:
        lines.append(f"User ID : {user_id or '-'}")
        lines.append(f"Name    : {name or '-'}")
        lines.append("-" * 60)
    if not report["modules"]:
        lines.append("No test modules found.")
    else:
        header = f"{'Module':<20}{'Total':>8}{'Passed':>8}{'Failed':>8}{'Skipped':>9}{'Score':>10}"
        lines.append(header)
        lines.append("-" * len(header))
        for m in report["modules"]:
            lines.append(
                f"{m['module']:<20}{m['total']:>8}{m['passed']:>8}"
                f"{m['failed']:>8}{m['skipped']:>9}{m['score']:>10.2f}"
            )
        lines.append("-" * len(header))
        lines.append(
            f"Tests passed: {report['total_passed']}/{report['total_tests']}"
        )
    lines.append(f"TOTAL SCORE: {report['total_score']:.2f} / 100")
    lines.append("=" * 60)
    return "\n".join(lines)


def save_report(report: Dict, report_dir: str, user_id: Optional[str], name: Optional[str]) -> str:
    """Archive the report as JSON in report_dir and return the file path."""
    os.makedirs(report_dir, exist_ok=True)
    safe_id = "".join(c if c.isalnum() or c in "-_" else "_" for c in (user_id or "anonymous"))
    stamp = time.strftime("%Y%m%d_%H%M%S")
    path = os.path.join(report_dir, f"score_{safe_id}_{stamp}.json")
    payload = dict(report)
    payload["user_id"] = user_id
    payload["name"] = name
    payload["timestamp"] = stamp
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)
    return path


def main(user_id: Optional[str] = None, name: Optional[str] = None,
         report_dir: Optional[str] = None) -> int:
    """Run scoring, print the report, optionally archive it. Returns exit code."""
    report = compute_score()
    print(format_report(report, user_id, name))
    if report_dir:
        path = save_report(report, report_dir, user_id, name)
        print(f"Report archived to: {path}")
    return 0 if report["total_score"] == 100 else 1


if __name__ == "__main__":
    sys.exit(main())
