"""Local automated test runner and score calculator.

Discovers ``tests/test_<module>.py`` files, runs them with unittest, and
computes a pass rate per module plus an overall score (0-100).
"""

import io
import os
import sys
import unittest

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

DEFAULT_TESTS_DIR = os.path.join(os.path.dirname(_SRC_DIR), "tests")


def _discover_test_files(tests_dir):
    """Return sorted test file names (e.g. ``test_utils.py``)."""
    return sorted(
        name for name in os.listdir(tests_dir)
        if name.startswith("test_") and name.endswith(".py")
    )


def _score_for_file(tests_dir, file_name):
    """Run all tests in one test file and return a score dictionary."""
    module_name = file_name[len("test_"):-len(".py")]
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=tests_dir, pattern=file_name,
                            top_level_dir=tests_dir)
    stream = io.StringIO()
    runner = unittest.TextTestRunner(stream=stream, verbosity=0)
    result = runner.run(suite)

    total = result.testsRun
    failed = len(result.failures)
    errors = len(result.errors)
    skipped = len(result.skipped)
    passed = max(total - failed - errors - skipped, 0)
    score = round(passed / total * 100, 2) if total else 0.0

    details = []
    for test, trace in list(result.failures) + list(result.errors):
        last_line = trace.strip().splitlines()[-1] if trace.strip() else "unknown error"
        details.append({"test": str(test), "message": last_line})

    return {
        "module": module_name,
        "file": file_name,
        "total": total,
        "passed": passed,
        "failed": failed,
        "errors": errors,
        "skipped": skipped,
        "score": score,
        "details": details,
    }


def evaluate(tests_dir=DEFAULT_TESTS_DIR):
    """Run every ``test_*.py`` file in ``tests_dir`` and compute scores.

    Returns a dictionary:
        {
          "modules": [per-module score dicts],
          "total_tests": int,
          "total_passed": int,
          "total_failed": int,   # failures + errors
          "total_score": float,  # weighted pass rate, 0-100
        }
    """
    modules = []
    if os.path.isdir(tests_dir):
        for file_name in _discover_test_files(tests_dir):
            modules.append(_score_for_file(tests_dir, file_name))

    total_tests = sum(m["total"] for m in modules)
    total_passed = sum(m["passed"] for m in modules)
    total_failed = sum(m["failed"] + m["errors"] for m in modules)
    total_score = round(total_passed / total_tests * 100, 2) if total_tests else 0.0

    return {
        "modules": modules,
        "total_tests": total_tests,
        "total_passed": total_passed,
        "total_failed": total_failed,
        "total_score": total_score,
    }


def format_report(result, name, user_id):
    """Build a human-readable score report string."""
    lines = []
    lines.append("=" * 60)
    lines.append("Local Score Report")
    lines.append(f"Name: {name}")
    lines.append(f"ID:   {user_id}")
    lines.append("=" * 60)
    if not result["modules"]:
        lines.append("No test files found.")
    for m in result["modules"]:
        lines.append(
            f"[{m['module']:<20}] passed {m['passed']}/{m['total']}  "
            f"failed {m['failed']}  errors {m['errors']}  "
            f"skipped {m['skipped']}  score {m['score']:.2f}"
        )
        for d in m["details"]:
            lines.append(f"    - {d['test']}: {d['message']}")
    lines.append("-" * 60)
    lines.append(
        f"Total: passed {result['total_passed']}/{result['total_tests']}  "
        f"failed {result['total_failed']}"
    )
    lines.append(f"TOTAL SCORE: {result['total_score']:.2f} / 100")
    lines.append("=" * 60)
    return "\n".join(lines)
