"""Test discovery, execution, and local score calculation.

Scores are computed per test module: module score = passed / total * 100.
The total score is the mean of all module scores.
"""

import contextlib
import datetime
import io
import os
import sys
import unittest
from collections import OrderedDict

_FAILED_TEST_CLASS = "_FailedTest"


def discover_tests(tests_dir):
    """Discover test_*.py files in ``tests_dir`` and return a TestSuite."""
    if not os.path.isdir(tests_dir):
        return unittest.TestSuite()
    loader = unittest.TestLoader()
    return loader.discover(
        start_dir=tests_dir,
        pattern="test_*.py",
        top_level_dir=tests_dir,
    )


def _flatten(suite):
    """Yield every individual test case contained in ``suite``."""
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _flatten(item)
        else:
            yield item


def _module_name(case):
    """Return the test module name a test case belongs to."""
    if type(case).__name__ == _FAILED_TEST_CLASS:
        # Import failure: the method name holds the module name.
        return case._testMethodName
    return case.id().split(".")[0]


def run_tests(tests_dir, verbosity=2):
    """Run all discovered tests with a text runner and return the TestResult."""
    suite = discover_tests(tests_dir)
    runner = unittest.TextTestRunner(verbosity=verbosity, stream=sys.stdout)
    return runner.run(suite)


def compute_score(tests_dir):
    """Run every test case silently and compute module and total scores.

    Returns a dict with keys:
      - "modules": OrderedDict of module -> {"total", "passed", "score"}
      - "total_tests", "passed_tests", "pass_rate"
      - "total_score": mean of module scores (0-100)
      - "failed_tests": list of failed test ids
    """
    modules = OrderedDict()
    failed_tests = []

    for case in _flatten(discover_tests(tests_dir)):
        module = _module_name(case)
        stats = modules.setdefault(module, {"total": 0, "passed": 0, "score": 0.0})
        stats["total"] += 1

        result = unittest.TestResult()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            case.run(result)

        if result.wasSuccessful() and not result.skipped:
            stats["passed"] += 1
        else:
            failed_tests.append(case.id())

    total_tests = 0
    passed_tests = 0
    for stats in modules.values():
        stats["score"] = round(stats["passed"] / stats["total"] * 100, 2) if stats["total"] else 0.0
        total_tests += stats["total"]
        passed_tests += stats["passed"]

    total_score = (
        round(sum(s["score"] for s in modules.values()) / len(modules), 2) if modules else 0.0
    )
    pass_rate = round(passed_tests / total_tests * 100, 2) if total_tests else 0.0

    return {
        "modules": modules,
        "total_tests": total_tests,
        "passed_tests": passed_tests,
        "pass_rate": pass_rate,
        "total_score": total_score,
        "failed_tests": failed_tests,
    }


def format_report(score, user_id, name):
    """Format a score dict as a human-readable text report."""
    lines = []
    lines.append("=" * 60)
    lines.append("Local Score Report")
    lines.append("=" * 60)
    lines.append(f"User ID   : {user_id}")
    lines.append(f"Name      : {name}")
    lines.append(f"Generated : {datetime.datetime.now().isoformat(timespec='seconds')}")
    lines.append("-" * 60)
    lines.append(f"{'Module':<30}{'Passed':>10}{'Total':>10}{'Score':>10}")
    for module, stats in score["modules"].items():
        lines.append(
            f"{module:<30}{stats['passed']:>10}{stats['total']:>10}{stats['score']:>9.2f}%"
        )
    lines.append("-" * 60)
    lines.append(f"Tests passed : {score['passed_tests']} / {score['total_tests']}")
    lines.append(f"Pass rate    : {score['pass_rate']:.2f}%")
    lines.append(f"TOTAL SCORE  : {score['total_score']:.2f} / 100")
    if score["failed_tests"]:
        lines.append("-" * 60)
        lines.append("Failed / skipped tests:")
        for test_id in score["failed_tests"]:
            lines.append(f"  - {test_id}")
    lines.append("=" * 60)
    return "\n".join(lines)
