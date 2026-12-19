"""Local scoring script.

Runs the unit tests in the ``tests/`` directory, computes the pass rate of each
test module, derives a total score (mean of module pass rates, 0-100), prints a
report and archives it as JSON together with the submitter's identity.
"""

import datetime
import io
import json
import os
import re
import sys
import unittest

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")
REPORTS_DIR = os.path.join(PROJECT_ROOT, "reports")


def ensure_paths():
    """Make both the project root and src/ importable for the tests."""
    for path in (PROJECT_ROOT, SRC_DIR):
        if path not in sys.path:
            sys.path.insert(0, path)


def _flatten(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _flatten(item)
        elif item is not None:
            yield item


def discover_tests(tests_dir=TESTS_DIR):
    """Discover test cases in ``tests_dir``; returns a unittest suite."""
    ensure_paths()
    loader = unittest.TestLoader()
    if not os.path.isdir(tests_dir):
        return unittest.TestSuite()
    return loader.discover(start_dir=tests_dir, pattern="test_*.py", top_level_dir=tests_dir)


def evaluate(tests_dir=TESTS_DIR):
    """Run the tests and compute per-module and total scores.

    Returns a dict with keys:
      modules: {module_name: {total, passed, failed, skipped, pass_rate}}
      total_tests, total_passed, total_failed
      total_score: mean of module pass rates, rounded to 2 decimals (0-100)
      pass_rate: overall percentage of passed tests
    """
    suite = discover_tests(tests_dir)
    tests = list(_flatten(suite))

    stream = io.StringIO()
    runner = unittest.TextTestRunner(stream=stream, verbosity=0)
    result = runner.run(suite)

    failed_ids = {test.id() for test, _ in list(result.failures) + list(result.errors)}
    skipped_ids = {test.id() for test, _ in result.skipped}

    modules = {}
    for test in tests:
        module_name = type(test).__module__
        stats = modules.setdefault(
            module_name, {"total": 0, "passed": 0, "failed": 0, "skipped": 0, "pass_rate": 0.0}
        )
        stats["total"] += 1
        test_id = test.id()
        if test_id in failed_ids:
            stats["failed"] += 1
        elif test_id in skipped_ids:
            stats["skipped"] += 1
        else:
            stats["passed"] += 1

    for stats in modules.values():
        if stats["total"]:
            stats["pass_rate"] = round(stats["passed"] / stats["total"] * 100, 2)

    module_scores = [stats["pass_rate"] for stats in modules.values()]
    total_score = round(sum(module_scores) / len(module_scores), 2) if module_scores else 0.0

    total_tests = sum(s["total"] for s in modules.values())
    total_passed = sum(s["passed"] for s in modules.values())
    total_failed = sum(s["failed"] for s in modules.values())
    overall_rate = round(total_passed / total_tests * 100, 2) if total_tests else 0.0

    return {
        "modules": dict(sorted(modules.items())),
        "total_tests": total_tests,
        "total_passed": total_passed,
        "total_failed": total_failed,
        "pass_rate": overall_rate,
        "total_score": total_score,
    }


def format_report(report):
    """Return a human-readable text report."""
    lines = []
    lines.append("=" * 64)
    lines.append("Local Score Report")
    lines.append("=" * 64)
    lines.append(f"User ID   : {report.get('user_id', '')}")
    lines.append(f"Name      : {report.get('name', '')}")
    lines.append(f"Timestamp : {report.get('timestamp', '')}")
    lines.append("-" * 64)
    lines.append(f"{'Module':<34}{'Total':>7}{'Pass':>7}{'Fail':>7}{'Rate%':>9}")
    for module, stats in report["modules"].items():
        lines.append(
            f"{module:<34}{stats['total']:>7}{stats['passed']:>7}"
            f"{stats['failed']:>7}{stats['pass_rate']:>9.2f}"
        )
    if not report["modules"]:
        lines.append("(no tests found)")
    lines.append("-" * 64)
    lines.append(
        f"Tests: {report['total_tests']}  Passed: {report['total_passed']}  "
        f"Failed: {report['total_failed']}  Overall pass rate: {report['pass_rate']:.2f}%"
    )
    lines.append(f"TOTAL SCORE: {report['total_score']:.2f} / 100")
    lines.append("=" * 64)
    return "\n".join(lines)


def _sanitize(text):
    return re.sub(r"[^A-Za-z0-9_-]", "_", str(text)) or "anonymous"


def run_scoring(user_id="anonymous", name="", tests_dir=TESTS_DIR, reports_dir=REPORTS_DIR, write=True):
    """Evaluate the project, attach identity info, optionally archive the report.

    Returns a tuple ``(report_dict, report_path_or_None)``.
    """
    report = evaluate(tests_dir)
    now = datetime.datetime.now()
    report["user_id"] = user_id
    report["name"] = name
    report["timestamp"] = now.isoformat(timespec="seconds")

    report_path = None
    if write:
        os.makedirs(reports_dir, exist_ok=True)
        stamp = now.strftime("%Y%m%d_%H%M%S")
        report_path = os.path.join(reports_dir, f"report_{_sanitize(user_id)}_{stamp}.json")
        with open(report_path, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2, ensure_ascii=False)
    return report, report_path


def main(argv=None):
    user_id = "anonymous"
    name = ""
    if argv:
        if len(argv) > 0:
            user_id = argv[0]
        if len(argv) > 1:
            name = argv[1]
    report, path = run_scoring(user_id, name)
    print(format_report(report))
    if path:
        print(f"Report saved to: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
