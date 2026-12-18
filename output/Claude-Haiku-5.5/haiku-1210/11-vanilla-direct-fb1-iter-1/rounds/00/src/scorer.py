"""Local scoring script.

Discovers unit tests in the tests/ directory, runs them, and computes
per-module pass rates and an overall total score.
"""

import json
import os
import sys
import unittest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(PROJECT_ROOT, "src")
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")


def _flatten(suite):
    """Yield all individual test cases contained in a (possibly nested) suite."""
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _flatten(item)
        else:
            yield item


def _module_of(test):
    return type(test).__module__.split(".")[-1]


def run_scoring(tests_dir=TESTS_DIR):
    """Run all tests and compute scores.

    Returns a dict:
    {
        "modules": {module_name: {"total": int, "passed": int, "score": float}},
        "total_tests": int,
        "passed_tests": int,
        "total_score": float,   # mean of module scores, 0-100
    }
    """
    if not os.path.isdir(tests_dir):
        raise FileNotFoundError(f"tests directory not found: {tests_dir}")
    if SRC_DIR not in sys.path:
        sys.path.insert(0, SRC_DIR)

    loader = unittest.TestLoader()
    suite = loader.discover(
        start_dir=tests_dir, pattern="test*.py", top_level_dir=tests_dir
    )
    result = unittest.TestResult()
    suite.run(result)

    failed_ids = {test.id() for test, _ in result.failures}
    failed_ids |= {test.id() for test, _ in result.errors}
    skipped_ids = {test.id() for test, _ in result.skipped}

    modules = {}
    for test in _flatten(suite):
        name = _module_of(test)
        entry = modules.setdefault(name, {"total": 0, "passed": 0})
        entry["total"] += 1
        if test.id() not in failed_ids and test.id() not in skipped_ids:
            entry["passed"] += 1

    total_tests = 0
    passed_tests = 0
    for name, entry in modules.items():
        entry["score"] = round(
            entry["passed"] / entry["total"] * 100, 2
        ) if entry["total"] else 0.0
        total_tests += entry["total"]
        passed_tests += entry["passed"]

    total_score = round(
        sum(e["score"] for e in modules.values()) / len(modules), 2
    ) if modules else 0.0

    return {
        "modules": modules,
        "total_tests": total_tests,
        "passed_tests": passed_tests,
        "total_score": total_score,
    }


def format_report(summary, identity=None):
    """Return a human-readable text report for a scoring summary."""
    lines = []
    lines.append("=" * 60)
    lines.append("Local Score Report")
    if identity:
        for key, value in identity.items():
            lines.append(f"{key}: {value}")
    lines.append("=" * 60)
    lines.append(f"{'Module':<25}{'Passed':>10}{'Total':>10}{'Score':>12}")
    lines.append("-" * 60)
    for name in sorted(summary["modules"]):
        entry = summary["modules"][name]
        lines.append(
            f"{name:<25}{entry['passed']:>10}{entry['total']:>10}"
            f"{entry['score']:>11.2f}%"
        )
    lines.append("-" * 60)
    lines.append(
        f"{'TOTAL':<25}{summary['passed_tests']:>10}"
        f"{summary['total_tests']:>10}{summary['total_score']:>11.2f}%"
    )
    lines.append("=" * 60)
    return "\n".join(lines)


def save_json(summary, path, identity=None):
    """Write the scoring summary (with identity info) to a JSON file."""
    payload = dict(summary)
    if identity:
        payload["identity"] = identity
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)


if __name__ == "__main__":
    summary = run_scoring()
    print(format_report(summary))
    sys.exit(0 if summary["passed_tests"] == summary["total_tests"] else 1)
