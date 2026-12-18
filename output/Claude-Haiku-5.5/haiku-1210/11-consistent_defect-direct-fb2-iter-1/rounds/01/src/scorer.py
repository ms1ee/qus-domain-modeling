"""Local score feedback: runs unit tests per module and computes pass rates and scores."""

import io
import os
import unittest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")


def discover_test_files(tests_dir=TESTS_DIR):
    """Return sorted names of test files (test_*.py) in ``tests_dir``."""
    if not os.path.isdir(tests_dir):
        return []
    return sorted(
        name for name in os.listdir(tests_dir)
        if name.startswith("test_") and name.endswith(".py")
    )


def _run_test_file(file_name, tests_dir):
    """Run the tests of a single test file and return its statistics."""
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=tests_dir, pattern=file_name, top_level_dir=tests_dir)
    runner = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0)
    result = runner.run(suite)

    total = result.testsRun
    failed = len(result.failures) + len(result.errors)
    skipped = len(result.skipped)
    passed = max(total - failed - skipped, 0)
    score = round(passed / total * 100, 2) if total else 0.0
    return {
        "module": file_name[len("test_"):-len(".py")],
        "file": file_name,
        "total": total,
        "passed": passed,
        "failed": failed,
        "skipped": skipped,
        "score": score,
    }


def run_scoring(tests_dir=TESTS_DIR):
    """Run all module tests and return a report dictionary.

    Report keys: modules (list of per-module dicts), total_tests, total_passed,
    total_failed, total_skipped, total_score (percentage of passed tests).
    """
    modules = [_run_test_file(name, tests_dir) for name in discover_test_files(tests_dir)]
    total_tests = sum(m["total"] for m in modules)
    total_passed = sum(m["passed"] for m in modules)
    total_failed = sum(m["failed"] for m in modules)
    total_skipped = sum(m["skipped"] for m in modules)
    total_score = round(total_passed / total_tests * 100, 2) if total_tests else 0.0
    return {
        "modules": modules,
        "total_tests": total_tests,
        "total_passed": total_passed,
        "total_failed": total_failed,
        "total_skipped": total_skipped,
        "total_score": total_score,
    }


def format_report(report):
    """Format a scoring report as human-readable text."""
    lines = []
    lines.append("=" * 64)
    lines.append(f"{'Module':<24}{'Total':>8}{'Passed':>8}{'Failed':>8}{'Skip':>6}{'Score':>9}")
    lines.append("-" * 64)
    for m in report["modules"]:
        lines.append(
            f"{m['module']:<24}{m['total']:>8}{m['passed']:>8}"
            f"{m['failed']:>8}{m['skipped']:>6}{m['score']:>8.2f}%"
        )
    if not report["modules"]:
        lines.append("No test files found.")
    lines.append("-" * 64)
    lines.append(
        f"{'TOTAL':<24}{report['total_tests']:>8}{report['total_passed']:>8}"
        f"{report['total_failed']:>8}{report['total_skipped']:>6}{report['total_score']:>8.2f}%"
    )
    lines.append("=" * 64)
    return "\n".join(lines)
