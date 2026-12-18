"""Local scoring script.

Runs the unit tests in the ``tests/`` directory module by module and reports
per-module pass rates and an overall score.
"""

import io
import os
import sys
import unittest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(PROJECT_ROOT, "src")
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")

if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)


def discover_test_modules(tests_dir=TESTS_DIR):
    """Return sorted names of test files matching ``test_*.py``."""
    if not os.path.isdir(tests_dir):
        return []
    return sorted(
        name
        for name in os.listdir(tests_dir)
        if name.startswith("test_") and name.endswith(".py")
    )


def run_module_tests(file_name, tests_dir=TESTS_DIR):
    """Run tests from a single test file and return a result dict."""
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=tests_dir, pattern=file_name, top_level_dir=tests_dir)
    stream = io.StringIO()
    runner = unittest.TextTestRunner(stream=stream, verbosity=0)
    result = runner.run(suite)
    total = result.testsRun
    failed = len(result.failures) + len(result.errors)
    passed = max(total - failed, 0)
    rate = (passed / total * 100.0) if total else 0.0
    return {
        "module": file_name,
        "total": total,
        "passed": passed,
        "failed": failed,
        "pass_rate": rate,
    }


def compute_scores(tests_dir=TESTS_DIR):
    """Run all test modules and return (module_results, total_score)."""
    results = [run_module_tests(name, tests_dir) for name in discover_test_modules(tests_dir)]
    total_cases = sum(r["total"] for r in results)
    total_passed = sum(r["passed"] for r in results)
    total_score = (total_passed / total_cases * 100.0) if total_cases else 0.0
    return results, total_score


def format_report(results, total_score, user_id=None, name=None):
    """Build a human-readable score report string."""
    lines = []
    lines.append("=" * 60)
    lines.append("Local Score Report")
    if user_id:
        lines.append(f"User ID : {user_id}")
    if name:
        lines.append(f"Name    : {name}")
    lines.append("=" * 60)
    lines.append(f"{'Module':<30}{'Total':>8}{'Passed':>8}{'Failed':>8}{'Rate':>9}")
    lines.append("-" * 60)
    for r in results:
        lines.append(
            f"{r['module']:<30}{r['total']:>8}{r['passed']:>8}{r['failed']:>8}"
            f"{r['pass_rate']:>8.1f}%"
        )
    lines.append("-" * 60)
    lines.append(f"Total score: {total_score:.2f} / 100")
    lines.append("=" * 60)
    return "\n".join(lines)


def main(user_id=None, name=None, tests_dir=TESTS_DIR):
    """Compute scores, print the report, and return the total score."""
    results, total_score = compute_scores(tests_dir)
    print(format_report(results, total_score, user_id=user_id, name=name))
    return total_score


if __name__ == "__main__":
    main()
