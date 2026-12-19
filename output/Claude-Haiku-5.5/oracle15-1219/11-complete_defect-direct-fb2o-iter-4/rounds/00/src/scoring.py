"""Local test execution and scoring.

Discovers unit tests in the project's tests/ directory, runs them, groups
results by module (test_<module>.py -> <module>), and computes pass rates
and a total score.
"""

import datetime
import io
import json
import os
import sys
import unittest

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")


def _ensure_src_on_path():
    if SRC_DIR not in sys.path:
        sys.path.insert(0, SRC_DIR)


def _flatten(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _flatten(item)
        else:
            yield item


def _module_name(test):
    module = type(test).__module__
    if module.startswith("test_"):
        return module[len("test_"):]
    return module


def _discover():
    _ensure_src_on_path()
    if not os.path.isdir(TESTS_DIR):
        return unittest.TestSuite()
    loader = unittest.TestLoader()
    return loader.discover(TESTS_DIR, pattern="test_*.py", top_level_dir=TESTS_DIR)


def run_tests(verbosity=2):
    """Run all unit tests with a text runner. Returns True if all passed."""
    suite = _discover()
    if suite.countTestCases() == 0:
        print("No tests found in", TESTS_DIR)
        return True
    runner = unittest.TextTestRunner(verbosity=verbosity)
    result = runner.run(suite)
    return result.wasSuccessful()


def run_scoring(user_id=None, user_name=None, output=None, stream=None):
    """Run tests, compute per-module pass rates and total score.

    Returns a report dict and prints a human-readable summary.
    """
    out = stream if stream is not None else sys.stdout
    suite = _discover()
    tests = list(_flatten(suite))

    result = unittest.TestResult()
    if tests:
        suite.run(result)

    failed_ids = set()
    for test, _ in list(result.failures) + list(result.errors):
        base = getattr(test, "test_case", test)
        failed_ids.add(base.id())

    modules = {}
    for test in tests:
        name = _module_name(test)
        entry = modules.setdefault(name, {"total": 0, "passed": 0})
        entry["total"] += 1
        if test.id() not in failed_ids:
            entry["passed"] += 1

    total_tests = len(tests)
    passed_tests = sum(entry["passed"] for entry in modules.values())

    module_report = {}
    for name in sorted(modules):
        entry = modules[name]
        rate = entry["passed"] / entry["total"] if entry["total"] else 0.0
        module_report[name] = {
            "total": entry["total"],
            "passed": entry["passed"],
            "pass_rate": round(rate * 100, 2),
            "score": round(rate * 100, 2),
        }

    total_score = round(passed_tests / total_tests * 100, 2) if total_tests else 0.0

    report = {
        "user_id": user_id,
        "user_name": user_name,
        "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
        "modules": module_report,
        "total_tests": total_tests,
        "passed_tests": passed_tests,
        "total_score": total_score,
    }

    print("=" * 60, file=out)
    print("Score Report", file=out)
    print(f"User ID  : {user_id or '-'}", file=out)
    print(f"User Name: {user_name or '-'}", file=out)
    print(f"Time     : {report['timestamp']}", file=out)
    print("-" * 60, file=out)
    if not module_report:
        print("No tests were discovered.", file=out)
    for name, info in module_report.items():
        print(
            f"Module {name:<20} passed {info['passed']}/{info['total']}"
            f"  pass rate {info['pass_rate']:6.2f}%  score {info['score']:6.2f}",
            file=out,
        )
    print("-" * 60, file=out)
    print(f"Total: passed {passed_tests}/{total_tests}  TOTAL SCORE: {total_score:.2f}", file=out)
    print("=" * 60, file=out)

    if output:
        directory = os.path.dirname(os.path.abspath(output))
        os.makedirs(directory, exist_ok=True)
        with open(output, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2, ensure_ascii=False)
        print(f"Report saved to {output}", file=out)

    return report


def capture_tests_quietly():
    """Run tests without printing output; returns the TestResult."""
    suite = _discover()
    result = unittest.TestResult()
    buffer = io.StringIO()
    if suite.countTestCases():
        suite.run(result)
    buffer.close()
    return result
