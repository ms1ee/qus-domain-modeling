"""Local scoring: runs unit tests in tests/ and reports per-module pass rates."""

import io
import json
import os
import sys
import time
import unittest


def _module_name(filename):
    """Convert 'test_xxx.py' to 'xxx'."""
    base = filename[:-3] if filename.endswith(".py") else filename
    return base[len("test_"):] if base.startswith("test_") else base


def run_module_tests(tests_dir, filename):
    """Run tests from a single test file and return a result dict."""
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=tests_dir, pattern=filename,
                            top_level_dir=tests_dir)
    stream = io.StringIO()
    runner = unittest.TextTestRunner(stream=stream, verbosity=0)
    result = runner.run(suite)
    total = result.testsRun
    failed = len(result.failures) + len(result.errors)
    passed = max(total - failed, 0)
    pass_rate = (passed / total * 100.0) if total else 0.0
    return {
        "module": _module_name(filename),
        "file": filename,
        "total": total,
        "passed": passed,
        "failed": failed,
        "pass_rate": round(pass_rate, 2),
        "details": {
            "failures": [str(t) for t, _ in result.failures],
            "errors": [str(t) for t, _ in result.errors],
        },
    }


def run_all(tests_dir):
    """Run all test_*.py files in tests_dir and return a report dict."""
    if not os.path.isdir(tests_dir):
        raise FileNotFoundError(f"tests directory not found: {tests_dir}")
    if tests_dir not in sys.path:
        sys.path.insert(0, tests_dir)

    files = sorted(
        f for f in os.listdir(tests_dir)
        if f.startswith("test_") and f.endswith(".py")
    )
    modules = [run_module_tests(tests_dir, f) for f in files]

    total = sum(m["total"] for m in modules)
    passed = sum(m["passed"] for m in modules)
    total_score = round(passed / total * 100.0, 2) if total else 0.0
    module_scores = [m["pass_rate"] for m in modules]
    average_module_score = (
        round(sum(module_scores) / len(module_scores), 2) if module_scores else 0.0
    )
    return {
        "modules": modules,
        "total_tests": total,
        "passed_tests": passed,
        "total_score": total_score,
        "average_module_score": average_module_score,
        "all_passed": total > 0 and passed == total,
    }


def format_report(report, user_id, name):
    """Return a human-readable text report."""
    lines = []
    lines.append("=" * 60)
    lines.append("Local Score Report")
    lines.append(f"User ID : {user_id}")
    lines.append(f"Name    : {name}")
    lines.append("=" * 60)
    lines.append(f"{'Module':<25}{'Passed':>10}{'Total':>8}{'Score':>10}")
    lines.append("-" * 60)
    for m in report["modules"]:
        lines.append(
            f"{m['module']:<25}{m['passed']:>10}{m['total']:>8}{m['pass_rate']:>9.2f}%"
        )
    lines.append("-" * 60)
    lines.append(
        f"Total tests passed: {report['passed_tests']}/{report['total_tests']}"
    )
    lines.append(f"Average module score: {report['average_module_score']:.2f}")
    lines.append(f"TOTAL SCORE: {report['total_score']:.2f}")
    lines.append("=" * 60)
    return "\n".join(lines)


def save_report(report, reports_dir, user_id, name):
    """Save the report as JSON in reports_dir and return the file path."""
    os.makedirs(reports_dir, exist_ok=True)
    timestamp = time.strftime("%Y%m%d_%H%M%S")
    safe_id = "".join(c if c.isalnum() or c in "-_" else "_" for c in str(user_id))
    path = os.path.join(reports_dir, f"score_{safe_id}_{timestamp}.json")
    payload = dict(report)
    payload["user_id"] = user_id
    payload["name"] = name
    payload["timestamp"] = timestamp
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)
    return path
