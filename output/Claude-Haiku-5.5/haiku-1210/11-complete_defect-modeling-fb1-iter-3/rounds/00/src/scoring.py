"""Local scoring script.

Runs the unit tests in the ``tests/`` directory, computes per-module pass
rates and scores, and produces a score report that can be printed as text
or JSON and archived together with the submitter's identity.
"""

import io
import json
import os
import re
import sys
import unittest
from datetime import datetime

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")
REPORTS_DIR = os.path.join(PROJECT_ROOT, "reports")

for _path in (PROJECT_ROOT, SRC_DIR):
    if _path not in sys.path:
        sys.path.insert(0, _path)

# Human-readable labels for test modules (test_<name>.py -> <name>).
MODULE_LABELS = {
    "utils": "Data Processing Module",
    "cli": "Command-Line Interface",
    "scoring": "Scoring Script",
}


def _flatten(suite):
    """Yield every individual test case from a (possibly nested) suite."""
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _flatten(item)
        else:
            yield item


def _module_of(test_id):
    """Map a test id such as ``test_utils.TestX.test_y`` to ``utils``."""
    head = test_id.split(".")[0]
    if head.startswith("test_"):
        return head[len("test_"):]
    return head


def discover_suite(tests_dir=TESTS_DIR):
    """Discover the unit test suite under ``tests_dir``."""
    loader = unittest.TestLoader()
    if not os.path.isdir(tests_dir):
        return unittest.TestSuite()
    return loader.discover(start_dir=tests_dir, pattern="test_*.py",
                           top_level_dir=tests_dir)


def evaluate(tests_dir=TESTS_DIR, employee_id=None, user_name=None):
    """Run the tests and build a score report dictionary.

    Each test module receives a pass rate (0..1) and a score (0..100).
    The total score is the unweighted mean of module scores.
    """
    suite = discover_suite(tests_dir)
    all_tests = list(_flatten(suite))

    totals = {}
    for test in all_tests:
        module = _module_of(test.id())
        totals[module] = totals.get(module, 0) + 1

    failed_ids = set()
    if all_tests:
        stream = io.StringIO()
        runner = unittest.TextTestRunner(stream=stream, verbosity=0)
        result = runner.run(suite)
        for test, _ in list(result.failures) + list(result.errors):
            failed_ids.add(test.id())

    failures = {}
    for test_id in failed_ids:
        module = _module_of(test_id)
        failures[module] = failures.get(module, 0) + 1

    modules = []
    for module in sorted(totals):
        total = totals[module]
        failed = failures.get(module, 0)
        passed = total - failed
        pass_rate = passed / total if total else 0.0
        modules.append({
            "module": module,
            "label": MODULE_LABELS.get(module, module),
            "totalTests": total,
            "passedTests": passed,
            "failedTests": failed,
            "passRate": round(pass_rate, 4),
            "score": round(pass_rate * 100, 2),
        })

    total_score = round(sum(m["score"] for m in modules) / len(modules), 2) if modules else 0.0
    all_passed = bool(modules) and all(m["failedTests"] == 0 for m in modules)

    return {
        "generatedAt": datetime.now().isoformat(timespec="seconds"),
        "submission": {
            "employeeId": employee_id or "anonymous",
            "userName": user_name or "anonymous",
        },
        "modules": modules,
        "totalScore": total_score,
        "allPassed": all_passed,
    }


def format_text(report):
    """Render a score report as human-readable text."""
    submission = report["submission"]
    lines = [
        "=" * 60,
        "Score Report",
        "=" * 60,
        "Generated at : {}".format(report["generatedAt"]),
        "Employee ID  : {}".format(submission["employeeId"]),
        "User name    : {}".format(submission["userName"]),
        "-" * 60,
        "{:<28} {:>7} {:>7} {:>9} {:>8}".format("Module", "Total", "Passed", "PassRate", "Score"),
    ]
    for m in report["modules"]:
        lines.append("{:<28} {:>7} {:>7} {:>8.1f}% {:>8.2f}".format(
            m["label"][:28], m["totalTests"], m["passedTests"],
            m["passRate"] * 100, m["score"]))
    if not report["modules"]:
        lines.append("No tests were found.")
    lines.append("-" * 60)
    lines.append("Total score: {:.2f} / 100".format(report["totalScore"]))
    lines.append("Result     : {}".format("ALL TESTS PASSED" if report["allPassed"] else "SOME TESTS FAILED"))
    lines.append("=" * 60)
    return "\n".join(lines)


def _sanitize(text):
    return re.sub(r"[^A-Za-z0-9_-]+", "_", text) or "anonymous"


def save_report(report, reports_dir=REPORTS_DIR):
    """Write the report as JSON into ``reports_dir`` and return the file path."""
    os.makedirs(reports_dir, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    name = "{}_{}.json".format(_sanitize(report["submission"]["employeeId"]), stamp)
    path = os.path.join(reports_dir, name)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, ensure_ascii=False)
    return path


def render(report, output_format="text"):
    """Return the report as a string in the requested format."""
    if output_format == "json":
        return json.dumps(report, indent=2, ensure_ascii=False)
    return format_text(report)


if __name__ == "__main__":
    from main import main as _main
    sys.exit(_main(["score"] + sys.argv[1:]))
