"""Local test scoring and reporting.

Discovers unit tests in the tests/ directory, runs them, and computes
per-module pass rates and an overall total score.
"""

import io
import json
import os
import time
import unittest


def _iter_cases(suite):
    """Yield every individual TestCase contained in a (possibly nested) suite."""
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _iter_cases(item)
        else:
            yield item


def _module_key(case):
    """Map a test case to a module name, e.g. test_utils -> utils."""
    name = type(case).__module__.split(".")[-1]
    if name.startswith("test_"):
        name = name[len("test_"):]
    return name


def evaluate(tests_dir, user_id=None, name=None):
    """Run all tests under tests_dir and return a score report dict."""
    report = {
        "user_id": user_id,
        "name": name,
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "tests_dir": os.path.abspath(tests_dir),
        "tests_run": 0,
        "modules": {},
        "total_score": 0.0,
        "all_passed": False,
        "note": "",
    }

    if not os.path.isdir(tests_dir):
        report["note"] = "tests directory not found"
        return report

    loader = unittest.TestLoader()
    suite = loader.discover(
        start_dir=tests_dir, pattern="test*.py", top_level_dir=tests_dir
    )

    stream = io.StringIO()
    runner = unittest.TextTestRunner(stream=stream, verbosity=0)
    result = runner.run(suite)

    failed_ids = {id(test) for test, _ in result.failures + result.errors}
    skipped_ids = {id(test) for test, _ in result.skipped}

    modules = {}
    for case in _iter_cases(suite):
        key = _module_key(case)
        stats = modules.setdefault(
            key, {"total": 0, "passed": 0, "failed": 0, "skipped": 0, "score": 0.0}
        )
        stats["total"] += 1
        if id(case) in skipped_ids:
            stats["skipped"] += 1
        elif id(case) in failed_ids:
            stats["failed"] += 1
        else:
            stats["passed"] += 1

    for stats in modules.values():
        stats["score"] = round(100.0 * stats["passed"] / stats["total"], 2) if stats["total"] else 0.0

    total_tests = sum(s["total"] for s in modules.values())
    total_passed = sum(s["passed"] for s in modules.values())
    module_scores = [s["score"] for s in modules.values()]

    report["tests_run"] = total_tests
    report["modules"] = dict(sorted(modules.items()))
    report["total_score"] = round(sum(module_scores) / len(module_scores), 2) if module_scores else 0.0
    report["all_passed"] = total_tests > 0 and total_passed == total_tests
    return report


def format_report(report):
    """Build a human-readable text report."""
    lines = []
    lines.append("=" * 60)
    lines.append("Local Score Report")
    lines.append("=" * 60)
    lines.append(f"User ID   : {report.get('user_id') or '-'}")
    lines.append(f"Name      : {report.get('name') or '-'}")
    lines.append(f"Timestamp : {report.get('timestamp')}")
    lines.append("-" * 60)
    if report.get("note"):
        lines.append(f"Note: {report['note']}")
    lines.append(f"{'Module':<24}{'Total':>8}{'Passed':>8}{'Failed':>8}{'Skipped':>9}{'Score':>9}")
    for module, s in report["modules"].items():
        lines.append(
            f"{module:<24}{s['total']:>8}{s['passed']:>8}{s['failed']:>8}{s['skipped']:>9}{s['score']:>8.2f}%"
        )
    lines.append("-" * 60)
    lines.append(f"Tests run : {report['tests_run']}")
    lines.append(f"TOTAL SCORE: {report['total_score']:.2f} / 100")
    lines.append("=" * 60)
    return "\n".join(lines)


def print_report(report):
    """Print the text report to stdout."""
    print(format_report(report))


def save_report(report, path):
    """Write the report as JSON to path, creating parent directories if needed."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2, ensure_ascii=False)
    return path
