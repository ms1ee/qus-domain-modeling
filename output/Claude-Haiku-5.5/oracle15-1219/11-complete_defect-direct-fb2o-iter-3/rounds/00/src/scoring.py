"""Local scoring: runs the unit tests in tests/ and computes pass rates.

Each tests/test_<name>.py file is treated as one functional module.
Module score = passed tests / total tests * 100.
Total score = equal-weighted average of all module scores.
"""

import glob
import io
import json
import os
import unittest
from datetime import datetime, timezone
from typing import Dict, List, Optional


def discover_test_files(tests_dir: str) -> List[str]:
    """Return sorted test file names (test_*.py) inside tests_dir."""
    pattern = os.path.join(tests_dir, "test_*.py")
    return sorted(os.path.basename(path) for path in glob.glob(pattern))


def _module_name(filename: str) -> str:
    stem = os.path.splitext(filename)[0]
    return stem[len("test_"):] if stem.startswith("test_") else stem


def score_module(tests_dir: str, filename: str) -> Dict[str, object]:
    """Run the tests of a single test file and return its statistics."""
    loader = unittest.TestLoader()
    try:
        suite = loader.discover(
            start_dir=tests_dir, pattern=filename, top_level_dir=tests_dir
        )
    except Exception as exc:  # pragma: no cover - defensive
        return {
            "module": _module_name(filename),
            "file": filename,
            "total": 0,
            "passed": 0,
            "failed": 0,
            "score": 0.0,
            "error": str(exc),
        }

    stream = io.StringIO()
    runner = unittest.TextTestRunner(stream=stream, verbosity=0)
    result = runner.run(suite)
    total = result.testsRun
    failed = len(result.failures) + len(result.errors)
    passed = max(total - failed, 0)
    score = round(passed / total * 100, 2) if total else 0.0
    return {
        "module": _module_name(filename),
        "file": filename,
        "total": total,
        "passed": passed,
        "failed": failed,
        "score": score,
        "error": None,
    }


def compute_scores(tests_dir: str) -> Dict[str, object]:
    """Compute per-module results and the total score for all test files."""
    modules = [score_module(tests_dir, name) for name in discover_test_files(tests_dir)]
    if modules:
        total_score = round(sum(m["score"] for m in modules) / len(modules), 2)
    else:
        total_score = 0.0
    total_tests = sum(m["total"] for m in modules)
    total_passed = sum(m["passed"] for m in modules)
    return {
        "modules": modules,
        "total_tests": total_tests,
        "total_passed": total_passed,
        "total_score": total_score,
    }


def build_report(
    user_id: Optional[str], name: Optional[str], scores: Dict[str, object]
) -> Dict[str, object]:
    """Combine identity information with scoring results."""
    return {
        "user_id": user_id or "",
        "name": name or "",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        **scores,
    }


def format_report(report: Dict[str, object]) -> str:
    """Render a human-readable text report."""
    lines = [
        "=" * 60,
        "Score Report",
        "=" * 60,
        f"User ID   : {report['user_id'] or '-'}",
        f"Name      : {report['name'] or '-'}",
        f"Timestamp : {report['timestamp']}",
        "-" * 60,
        f"{'Module':<24}{'Passed':>8}{'Total':>8}{'Pass%':>10}",
        "-" * 60,
    ]
    for m in report["modules"]:
        lines.append(
            f"{m['module']:<24}{m['passed']:>8}{m['total']:>8}{m['score']:>9.2f}%"
        )
        if m.get("error"):
            lines.append(f"  ! error: {m['error']}")
    if not report["modules"]:
        lines.append("No test modules found.")
    lines.extend(
        [
            "-" * 60,
            f"Total tests : {report['total_passed']}/{report['total_tests']} passed",
            f"TOTAL SCORE : {report['total_score']:.2f} / 100",
            "=" * 60,
        ]
    )
    return "\n".join(lines)


def save_report(report: Dict[str, object], path: str) -> None:
    """Archive the report as JSON at the given path."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)


def run_all_tests(tests_dir: str, verbosity: int = 2) -> int:
    """Run the full test suite in tests_dir. Returns 0 on success, 1 otherwise."""
    if not os.path.isdir(tests_dir):
        print(f"Tests directory not found: {tests_dir}")
        return 1
    suite = unittest.TestLoader().discover(start_dir=tests_dir, top_level_dir=tests_dir)
    result = unittest.TextTestRunner(verbosity=verbosity).run(suite)
    return 0 if result.wasSuccessful() else 1
