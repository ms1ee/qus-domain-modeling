"""Local scoring: runs unit tests per module and computes pass rates."""
import io
import json
import os
import sys
import unittest
from datetime import datetime, timezone

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")


def _ensure_project_on_path():
    if PROJECT_ROOT not in sys.path:
        sys.path.insert(0, PROJECT_ROOT)


def _flatten(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _flatten(item)
        else:
            yield item


def _module_name(test):
    module = type(test).__module__.split(".")[-1]
    return module[len("test_"):] if module.startswith("test_") else module


def discover_tests():
    """Discover tests in the ``tests/`` directory, grouped by module name.

    Returns a dict: module name -> list of test cases.
    """
    _ensure_project_on_path()
    if not os.path.isdir(TESTS_DIR):
        return {}
    loader = unittest.TestLoader()
    suite = loader.discover(
        start_dir=TESTS_DIR, pattern="test_*.py", top_level_dir=TESTS_DIR
    )
    groups = {}
    for test in _flatten(suite):
        groups.setdefault(_module_name(test), []).append(test)
    return groups


def run_module_tests(tests):
    """Run a list of test cases and return counts and pass rate."""
    suite = unittest.TestSuite(tests)
    stream = io.StringIO()
    result = unittest.TextTestRunner(stream=stream, verbosity=0).run(suite)
    total = result.testsRun
    failed = len(result.failures) + len(result.errors)
    skipped = len(result.skipped)
    passed = max(total - failed - skipped, 0)
    pass_rate = passed / total if total else 0.0
    return {
        "total": total,
        "passed": passed,
        "failed": failed,
        "skipped": skipped,
        "pass_rate": pass_rate,
        "all_passed": total > 0 and failed == 0,
        "output": stream.getvalue(),
    }


def build_report(name="anonymous", identity="N/A"):
    """Run all tests and build a scoring report dictionary.

    Each module has equal weight; the total score is the mean of the module
    scores on a 0-100 scale.
    """
    groups = discover_tests()
    modules = []
    for module in sorted(groups):
        result = run_module_tests(groups[module])
        result["module"] = module
        result["score"] = round(result["pass_rate"] * 100, 2)
        modules.append(result)
    total_score = (
        round(sum(m["score"] for m in modules) / len(modules), 2)
        if modules
        else 0.0
    )
    return {
        "name": name,
        "id": identity,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "modules": [
            {k: v for k, v in m.items() if k != "output"} for m in modules
        ],
        "total_score": total_score,
        "max_score": 100,
    }


def format_report(report):
    """Return a human-readable text version of a report."""
    lines = [
        "=" * 60,
        "Scoring Report",
        "=" * 60,
        f"Name:      {report['name']}",
        f"ID:        {report['id']}",
        f"Timestamp: {report['timestamp']}",
        "-" * 60,
        f"{'Module':<20}{'Passed/Total':>14}{'Pass rate':>12}{'Score':>10}",
        "-" * 60,
    ]
    for m in report["modules"]:
        lines.append(
            f"{m['module']:<20}"
            f"{str(m['passed']) + '/' + str(m['total']):>14}"
            f"{m['pass_rate'] * 100:>11.2f}%"
            f"{m['score']:>10.2f}"
        )
    if not report["modules"]:
        lines.append("No tests found.")
    lines.append("-" * 60)
    lines.append(f"TOTAL SCORE: {report['total_score']:.2f} / {report['max_score']}")
    lines.append("=" * 60)
    return "\n".join(lines)


def write_report(report, path):
    """Write the report as JSON to ``path`` (creating directories)."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2, ensure_ascii=False)


def score(name="anonymous", identity="N/A", output=None):
    """Build, print and optionally archive the scoring report.

    Returns the total score.
    """
    report = build_report(name=name, identity=identity)
    print(format_report(report))
    if output:
        write_report(report, output)
        print(f"Report written to {output}")
    return report["total_score"]
