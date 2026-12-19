"""Local score feedback: runs unit tests per module and reports pass rates and scores."""

import datetime
import json
import os
import sys
import unittest
from collections import OrderedDict

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")
MAX_SCORE = 100.0


def _flatten(suite):
    """Yield every individual TestCase from a (possibly nested) suite."""
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _flatten(item)
        else:
            yield item


def _display_name(module_name):
    """Convert a test module name such as 'test_utils' into 'utils'."""
    if module_name.startswith("test_"):
        return module_name[len("test_"):]
    return module_name


def run_scoring(user_id=None, user_name=None, tests_dir=TESTS_DIR):
    """Run all tests, compute per-module pass rates and scores.

    Each module is scored as pass_rate * 100; the total score is the mean of
    the module scores. Skipped tests are not counted as passed.

    Returns:
        dict containing user identity, timestamp, per-module results and total score.
    """
    if PROJECT_ROOT not in sys.path:
        sys.path.insert(0, PROJECT_ROOT)
    if tests_dir not in sys.path:
        sys.path.insert(0, tests_dir)

    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=tests_dir, pattern="test_*.py", top_level_dir=tests_dir)

    groups = OrderedDict()
    for test in _flatten(suite):
        groups.setdefault(test.__class__.__module__, []).append(test)

    modules = []
    for module_name, tests in groups.items():
        result = unittest.TestResult()
        unittest.TestSuite(tests).run(result)
        total = result.testsRun
        failed = len(result.failures) + len(result.errors)
        skipped = len(result.skipped)
        passed = max(total - failed - skipped, 0)
        pass_rate = (passed / total) if total else 0.0
        modules.append(
            {
                "module": _display_name(module_name),
                "total_tests": total,
                "passed": passed,
                "failed": failed,
                "skipped": skipped,
                "pass_rate": round(pass_rate, 4),
                "score": round(pass_rate * MAX_SCORE, 2),
            }
        )

    total_score = round(sum(m["score"] for m in modules) / len(modules), 2) if modules else 0.0
    return {
        "user_id": user_id,
        "user_name": user_name,
        "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
        "modules": modules,
        "total_score": total_score,
        "max_score": MAX_SCORE,
    }


def format_report(report):
    """Return a human-readable text report."""
    lines = []
    lines.append("=" * 72)
    lines.append("Score Report")
    lines.append("User ID  : {}".format(report.get("user_id") or "-"))
    lines.append("User Name: {}".format(report.get("user_name") or "-"))
    lines.append("Time     : {}".format(report["timestamp"]))
    lines.append("-" * 72)
    lines.append("{:<20}{:>8}{:>8}{:>8}{:>8}{:>12}{:>10}".format(
        "Module", "Total", "Pass", "Fail", "Skip", "Pass Rate", "Score"))
    for m in report["modules"]:
        lines.append("{:<20}{:>8}{:>8}{:>8}{:>8}{:>11.1f}%{:>10.2f}".format(
            m["module"], m["total_tests"], m["passed"], m["failed"], m["skipped"],
            m["pass_rate"] * 100, m["score"]))
    lines.append("-" * 72)
    lines.append("Total Score: {:.2f} / {:.0f}".format(report["total_score"], report["max_score"]))
    lines.append("=" * 72)
    return "\n".join(lines)


def save_report(report, path):
    """Write the report as JSON to path, creating parent directories if needed."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2, ensure_ascii=False)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Run tests and produce a local score report.")
    parser.add_argument("--id", dest="user_id", default=None, help="Employee ID")
    parser.add_argument("--name", dest="user_name", default=None, help="User name")
    parser.add_argument("--output", default=None, help="Optional JSON report path")
    args = parser.parse_args()

    rep = run_scoring(user_id=args.user_id, user_name=args.user_name)
    print(format_report(rep))
    if args.output:
        save_report(rep, args.output)
        print("Report saved to {}".format(args.output))
    sys.exit(0 if rep["total_score"] >= MAX_SCORE else 1)
