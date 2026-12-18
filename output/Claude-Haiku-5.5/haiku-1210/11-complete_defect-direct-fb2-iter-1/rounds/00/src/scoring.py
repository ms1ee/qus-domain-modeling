"""Local scoring: runs the unit tests grouped by module and reports pass rates."""

import datetime
import io
import json
import os
import unittest


def _module_name_from_file(filename):
    """Map 'test_utils.py' -> 'utils'."""
    stem = os.path.splitext(filename)[0]
    if stem.startswith("test_"):
        stem = stem[len("test_"):]
    return stem


def _flatten(suite):
    """Yield all individual test cases in a (possibly nested) suite."""
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _flatten(item)
        else:
            yield item


def run_scoring(tests_dir, user_id="anonymous", user_name="anonymous"):
    """Run all tests in tests_dir, grouped by test file (module).

    Returns a dict report:
        {
          "user_id", "user_name", "timestamp",
          "modules": {module: {"total", "passed", "failed", "pass_rate", "score"}},
          "total": {"total", "passed", "failed", "pass_rate", "score"},
        }
    Score values are percentages in the range 0-100 (two decimals).
    """
    loader = unittest.TestLoader()
    module_stats = {}
    grand_total = 0
    grand_passed = 0

    test_files = sorted(
        f for f in os.listdir(tests_dir)
        if f.startswith("test_") and f.endswith(".py")
    ) if os.path.isdir(tests_dir) else []

    for filename in test_files:
        module = _module_name_from_file(filename)
        try:
            suite = loader.discover(start_dir=tests_dir, pattern=filename,
                                    top_level_dir=tests_dir)
        except Exception:
            module_stats[module] = {"total": 1, "passed": 0, "failed": 1,
                                    "pass_rate": 0.0, "score": 0.0}
            grand_total += 1
            continue

        cases = list(_flatten(suite))
        stream = io.StringIO()
        runner = unittest.TextTestRunner(stream=stream, verbosity=0)
        result = runner.run(unittest.TestSuite(cases))

        failed_ids = set()
        for test, _ in list(result.failures) + list(result.errors):
            failed_ids.add(test.id())
        total = result.testsRun
        failed = len(failed_ids)
        passed = max(total - failed, 0)
        rate = (passed / total) if total else 0.0
        module_stats[module] = {
            "total": total,
            "passed": passed,
            "failed": failed,
            "pass_rate": round(rate, 4),
            "score": round(rate * 100, 2),
        }
        grand_total += total
        grand_passed += passed

    grand_failed = grand_total - grand_passed
    grand_rate = (grand_passed / grand_total) if grand_total else 0.0
    return {
        "user_id": str(user_id),
        "user_name": str(user_name),
        "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
        "modules": module_stats,
        "total": {
            "total": grand_total,
            "passed": grand_passed,
            "failed": grand_failed,
            "pass_rate": round(grand_rate, 4),
            "score": round(grand_rate * 100, 2),
        },
    }


def format_report(report):
    """Return a human-readable text table of the scoring report."""
    lines = []
    lines.append("=" * 60)
    lines.append("Score Report")
    lines.append("User ID  : %s" % report["user_id"])
    lines.append("User Name: %s" % report["user_name"])
    lines.append("Time     : %s" % report["timestamp"])
    lines.append("-" * 60)
    lines.append("%-20s %8s %8s %8s %10s" % ("Module", "Total", "Passed", "Failed", "Score"))
    for name in sorted(report["modules"]):
        m = report["modules"][name]
        lines.append("%-20s %8d %8d %8d %9.2f%%" % (
            name, m["total"], m["passed"], m["failed"], m["score"]))
    lines.append("-" * 60)
    t = report["total"]
    lines.append("%-20s %8d %8d %8d %9.2f%%" % (
        "TOTAL", t["total"], t["passed"], t["failed"], t["score"]))
    lines.append("=" * 60)
    return "\n".join(lines)


def archive_report(report, archive_path):
    """Write the report as JSON to archive_path (creating directories as needed)."""
    directory = os.path.dirname(os.path.abspath(archive_path))
    os.makedirs(directory, exist_ok=True)
    with open(archive_path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2, ensure_ascii=False)
    return archive_path
