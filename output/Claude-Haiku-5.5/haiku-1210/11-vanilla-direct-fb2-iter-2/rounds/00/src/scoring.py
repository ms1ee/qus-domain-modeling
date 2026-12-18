"""Local automated test execution and score reporting."""

import io
import json
import os
import re
import time
import unittest
from collections import OrderedDict


def _flatten(suite):
    """Yield every individual test case in a (possibly nested) suite."""
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _flatten(item)
        else:
            yield item


def _module_label(module_name):
    """Turn a test module name such as 'test_utils' into 'utils'."""
    label = module_name.split(".")[-1]
    if label.startswith("test_"):
        label = label[len("test_"):]
    return label


def run_tests(tests_dir):
    """Discover and run tests in ``tests_dir`` and compute per-module scores.

    Returns a dict with keys:
        modules: OrderedDict of label -> {"total", "passed", "pass_rate"}
        total_tests, total_passed
        total_score: mean of module pass rates (0-100)
        summary: raw unittest output text
    """
    if not os.path.isdir(tests_dir):
        return {
            "modules": OrderedDict(),
            "total_tests": 0,
            "total_passed": 0,
            "total_score": 0.0,
            "summary": f"Tests directory not found: {tests_dir}",
        }

    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=tests_dir, pattern="test_*.py",
                            top_level_dir=tests_dir)

    stream = io.StringIO()
    runner = unittest.TextTestRunner(stream=stream, verbosity=1)
    result = runner.run(suite)

    not_passed = set()
    for test, _ in result.failures + result.errors:
        not_passed.add(test.id())
    for test, _ in result.skipped:
        not_passed.add(test.id())
    for test in result.unexpectedSuccesses:
        not_passed.add(test.id())

    modules = OrderedDict()
    for test in _flatten(suite):
        label = _module_label(type(test).__module__)
        entry = modules.setdefault(label, {"total": 0, "passed": 0})
        entry["total"] += 1
        if test.id() not in not_passed:
            entry["passed"] += 1

    for entry in modules.values():
        entry["pass_rate"] = (
            round(entry["passed"] / entry["total"] * 100, 2)
            if entry["total"] else 0.0
        )

    total_tests = sum(e["total"] for e in modules.values())
    total_passed = sum(e["passed"] for e in modules.values())
    if modules:
        total_score = round(
            sum(e["pass_rate"] for e in modules.values()) / len(modules), 2
        )
    else:
        total_score = 0.0

    return {
        "modules": modules,
        "total_tests": total_tests,
        "total_passed": total_passed,
        "total_score": total_score,
        "summary": stream.getvalue(),
    }


def _safe_name(text):
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "_", text).strip("_")
    return cleaned or "anonymous"


def build_report(scores, user_id, user_name):
    """Assemble a JSON-serialisable report dictionary."""
    return {
        "user_id": user_id,
        "user_name": user_name,
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "total_score": scores["total_score"],
        "total_tests": scores["total_tests"],
        "total_passed": scores["total_passed"],
        "modules": {
            label: {
                "total": info["total"],
                "passed": info["passed"],
                "pass_rate": info["pass_rate"],
            }
            for label, info in scores["modules"].items()
        },
    }


def save_report(report, report_dir):
    """Write the report as JSON into ``report_dir`` and return its path."""
    os.makedirs(report_dir, exist_ok=True)
    filename = f"score_{_safe_name(report['user_id'])}_{_safe_name(report['user_name'])}.json"
    path = os.path.join(report_dir, filename)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
    return path


def format_summary(report):
    """Return a human-readable score summary."""
    lines = [
        "=" * 60,
        f"Score report for {report['user_name']} (ID: {report['user_id']})",
        f"Time: {report['timestamp']}",
        "-" * 60,
        f"{'Module':<25}{'Passed':>10}{'Total':>10}{'Rate(%)':>12}",
    ]
    for label, info in report["modules"].items():
        lines.append(
            f"{label:<25}{info['passed']:>10}{info['total']:>10}{info['pass_rate']:>12.2f}"
        )
    lines.append("-" * 60)
    lines.append(
        f"Total tests passed: {report['total_passed']}/{report['total_tests']}"
    )
    lines.append(f"TOTAL SCORE: {report['total_score']:.2f} / 100")
    lines.append("=" * 60)
    return "\n".join(lines)


def run_scoring(tests_dir, report_dir, user_id, user_name):
    """Run tests, build the report, save it, and return (report, path, scores)."""
    scores = run_tests(tests_dir)
    report = build_report(scores, user_id, user_name)
    path = save_report(report, report_dir)
    return report, path, scores
