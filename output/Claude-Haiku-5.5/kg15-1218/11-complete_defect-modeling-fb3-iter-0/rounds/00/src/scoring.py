"""Local scoring script.

Discovers unit tests in the tests/ directory, runs them, and computes
per-module pass rates and an overall score. Results are written as a JSON
report that carries the submitter's identity (employee ID and name).
"""

import datetime
import io
import json
import os
import unittest

TEST_PATTERN = "test_*.py"
# Modules that must be covered; a missing module contributes 0 to the score.
EXPECTED_MODULES = ["utils"]


def _flatten(suite):
    """Yield every individual test case contained in a (nested) suite."""
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _flatten(item)
        else:
            yield item


def _module_name_of(test):
    """Map a test case to its module name, e.g. 'test_utils' -> 'utils'."""
    short = type(test).__module__.rsplit(".", 1)[-1]
    if short.startswith("test_"):
        short = short[len("test_"):]
    return short


def discover_tests(tests_dir):
    """Discover unit tests under tests_dir. Returns an empty suite if missing."""
    if not os.path.isdir(tests_dir):
        return unittest.TestSuite()
    loader = unittest.TestLoader()
    return loader.discover(
        start_dir=tests_dir,
        pattern=TEST_PATTERN,
        top_level_dir=tests_dir,
    )


def run_tests(tests_dir, stream=None, verbosity=1):
    """Run all discovered tests and return the unittest result object."""
    suite = discover_tests(tests_dir)
    runner = unittest.TextTestRunner(
        stream=stream if stream is not None else io.StringIO(),
        verbosity=verbosity,
    )
    return runner.run(suite)


def calculate_scores(tests_dir, stream=None):
    """Run tests and compute per-module statistics.

    Returns a dict with keys:
      - modules: {module_name: {total, passed, failed, passRate}}
      - totalTests, totalPassed, totalFailed
      - totalScore: average module pass rate * 100, rounded to 2 decimals
    """
    suite = discover_tests(tests_dir)
    tests = list(_flatten(suite))
    runner = unittest.TextTestRunner(
        stream=stream if stream is not None else io.StringIO(),
        verbosity=0,
    )
    result = runner.run(suite)

    failed_ids = {
        test.id() for test, _ in list(result.failures) + list(result.errors)
    }

    modules = {
        name: {"total": 0, "passed": 0, "failed": 0, "passRate": 0.0}
        for name in EXPECTED_MODULES
    }
    for test in tests:
        name = _module_name_of(test)
        entry = modules.setdefault(
            name, {"total": 0, "passed": 0, "failed": 0, "passRate": 0.0}
        )
        entry["total"] += 1
        if test.id() in failed_ids:
            entry["failed"] += 1
        else:
            entry["passed"] += 1

    for entry in modules.values():
        if entry["total"] > 0:
            entry["passRate"] = round(entry["passed"] / entry["total"], 4)
        else:
            entry["passRate"] = 0.0

    if modules:
        total_score = sum(e["passRate"] for e in modules.values()) / len(modules) * 100
    else:
        total_score = 0.0

    total_passed = sum(e["passed"] for e in modules.values())
    total_failed = sum(e["failed"] for e in modules.values())
    total_tests = sum(e["total"] for e in modules.values())

    return {
        "modules": modules,
        "totalTests": total_tests,
        "totalPassed": total_passed,
        "totalFailed": total_failed,
        "totalScore": round(total_score, 2),
    }


def build_report(employee_id, name, tests_dir, output_dir):
    """Run the scoring, write a JSON report to output_dir, and return it."""
    scores = calculate_scores(tests_dir)
    now = datetime.datetime.now()
    report = {
        "employeeId": employee_id or "",
        "name": name or "",
        "generatedAt": now.isoformat(timespec="seconds"),
        "totalScore": scores["totalScore"],
        "detailedScores": scores["modules"],
        "totalTests": scores["totalTests"],
        "totalPassed": scores["totalPassed"],
        "totalFailed": scores["totalFailed"],
    }

    os.makedirs(output_dir, exist_ok=True)
    file_name = "score_" + now.strftime("%Y%m%d_%H%M%S") + ".json"
    report["reportFile"] = os.path.join(output_dir, file_name)
    with open(report["reportFile"], "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2, ensure_ascii=False)
    return report


def format_report(report):
    """Return a human-readable text summary of a report."""
    lines = [
        "=" * 50,
        "Score Report",
        "=" * 50,
        f"Employee ID : {report.get('employeeId') or '-'}",
        f"Name        : {report.get('name') or '-'}",
        f"Generated at: {report.get('generatedAt')}",
        "-" * 50,
        f"{'Module':<20}{'Total':>8}{'Passed':>8}{'Failed':>8}{'PassRate':>12}",
    ]
    for name, entry in report.get("detailedScores", {}).items():
        lines.append(
            f"{name:<20}{entry['total']:>8}{entry['passed']:>8}"
            f"{entry['failed']:>8}{entry['passRate'] * 100:>11.2f}%"
        )
    lines.append("-" * 50)
    lines.append(f"Total score : {report.get('totalScore', 0.0):.2f} / 100")
    if "reportFile" in report:
        lines.append(f"Report file : {report['reportFile']}")
    lines.append("=" * 50)
    return "\n".join(lines)
