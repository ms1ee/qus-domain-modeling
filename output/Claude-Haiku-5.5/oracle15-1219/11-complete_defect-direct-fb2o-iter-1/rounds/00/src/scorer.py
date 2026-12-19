"""Local scoring script.

Runs every unit test module in the tests/ directory, computes per-module
pass rates and scores, and reports a total score. Optionally archives the
report as JSON together with the user identity.
"""

import io
import json
import os
import sys
import time
import unittest

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")

if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)


def discover_test_files(tests_dir=TESTS_DIR):
    """Return the sorted list of test_*.py file names in tests_dir."""
    if not os.path.isdir(tests_dir):
        return []
    return sorted(
        name
        for name in os.listdir(tests_dir)
        if name.startswith("test_") and name.endswith(".py")
    )


def evaluate_module(filename, tests_dir=TESTS_DIR):
    """Run one test module and return its statistics as a dict."""
    module_name = os.path.splitext(filename)[0]
    suite = unittest.defaultTestLoader.discover(
        tests_dir, pattern=filename, top_level_dir=tests_dir
    )
    stream = io.StringIO()
    result = unittest.TextTestRunner(stream=stream, verbosity=0).run(suite)

    total = result.testsRun
    failed = len(result.failures) + len(result.errors)
    skipped = len(result.skipped)
    passed = max(total - failed - skipped, 0)
    rate = (passed / total) if total else 0.0
    return {
        "module": module_name,
        "total": total,
        "passed": passed,
        "failed": failed,
        "skipped": skipped,
        "pass_rate": round(rate, 4),
        "score": round(rate * 100, 2),
    }


def compute_report(tests_dir=TESTS_DIR):
    """Evaluate all test modules and build the score report."""
    modules = [evaluate_module(f, tests_dir) for f in discover_test_files(tests_dir)]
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


def format_report(report, user_id=None, name=None):
    """Return a human-readable text table of the report."""
    lines = []
    lines.append("=" * 64)
    lines.append("Local Score Report")
    lines.append("User ID : {}".format(user_id or "-"))
    lines.append("Name    : {}".format(name or "-"))
    lines.append("=" * 64)
    lines.append("{:<28}{:>8}{:>8}{:>8}{:>12}".format(
        "Module", "Total", "Passed", "Failed", "Score"))
    lines.append("-" * 64)
    for m in report["modules"]:
        lines.append("{:<28}{:>8}{:>8}{:>8}{:>11.2f}".format(
            m["module"], m["total"], m["passed"], m["failed"], m["score"]))
    if not report["modules"]:
        lines.append("No test modules found.")
    lines.append("-" * 64)
    lines.append("Total tests : {}".format(report["total_tests"]))
    lines.append("Total passed: {}".format(report["total_passed"]))
    lines.append("TOTAL SCORE : {:.2f} / 100".format(report["total_score"]))
    lines.append("=" * 64)
    return "\n".join(lines)


def run_score(user_id=None, name=None, output=None, tests_dir=TESTS_DIR):
    """Compute the score, print it, and optionally archive it as JSON.

    Returns the report dictionary, extended with identity and timestamp.
    """
    report = compute_report(tests_dir)
    report["user_id"] = user_id
    report["name"] = name
    report["timestamp"] = time.strftime("%Y-%m-%d %H:%M:%S")

    print(format_report(report, user_id, name))

    if output:
        directory = os.path.dirname(os.path.abspath(output))
        os.makedirs(directory, exist_ok=True)
        with open(output, "w", encoding="utf-8") as fh:
            json.dump(report, fh, ensure_ascii=False, indent=2)
        print("Report archived to: {}".format(output))
    return report


if __name__ == "__main__":
    run_score()
