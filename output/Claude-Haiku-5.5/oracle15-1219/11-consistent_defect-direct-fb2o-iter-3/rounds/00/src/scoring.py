"""Local scoring: runs the unit tests in tests/ per module and computes scores."""

import io
import json
import os
import time
import unittest

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS_DIR = os.path.join(ROOT_DIR, "tests")
SCORES_DIR = os.path.join(ROOT_DIR, "scores")


def _module_name(filename: str) -> str:
    name = filename[:-3] if filename.endswith(".py") else filename
    return name[len("test_"):] if name.startswith("test_") else name


def discover_test_files(tests_dir: str = TESTS_DIR):
    if not os.path.isdir(tests_dir):
        return []
    return sorted(
        f for f in os.listdir(tests_dir)
        if f.startswith("test_") and f.endswith(".py")
    )


def run_module_tests(filename: str, tests_dir: str = TESTS_DIR) -> dict:
    """Run the tests of a single test file and return statistics."""
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=tests_dir, pattern=filename, top_level_dir=tests_dir)
    stream = io.StringIO()
    runner = unittest.TextTestRunner(stream=stream, verbosity=0)
    result = runner.run(suite)

    total = result.testsRun
    skipped = len(result.skipped)
    failed_ids = [t.id() for t, _ in result.failures + result.errors]
    failures = len(result.failures)
    errors = len(result.errors)
    passed = total - failures - errors - skipped
    pass_rate = (passed / total) if total else 0.0
    return {
        "module": _module_name(filename),
        "file": filename,
        "total": total,
        "passed": passed,
        "failed": failures,
        "errors": errors,
        "skipped": skipped,
        "pass_rate": round(pass_rate, 4),
        "score": round(pass_rate * 100, 2),
        "failed_tests": failed_ids,
    }


def compute_scores(tests_dir: str = TESTS_DIR) -> dict:
    """Run all module test files and compute module and total scores.

    Each module has equal weight; the total score is the mean of module scores.
    """
    modules = [run_module_tests(f, tests_dir) for f in discover_test_files(tests_dir)]
    total_score = round(sum(m["score"] for m in modules) / len(modules), 2) if modules else 0.0
    total_tests = sum(m["total"] for m in modules)
    total_passed = sum(m["passed"] for m in modules)
    return {
        "modules": modules,
        "total_score": total_score,
        "total_tests": total_tests,
        "total_passed": total_passed,
    }


def format_report(report: dict, employee_id: str, name: str) -> str:
    lines = []
    lines.append("=" * 64)
    lines.append("Local Score Report")
    lines.append(f"Employee ID : {employee_id}")
    lines.append(f"Name        : {name}")
    lines.append("=" * 64)
    lines.append(f"{'Module':<24}{'Passed':>8}{'Total':>8}{'Rate':>10}{'Score':>10}")
    lines.append("-" * 64)
    for m in report["modules"]:
        lines.append(
            f"{m['module']:<24}{m['passed']:>8}{m['total']:>8}"
            f"{m['pass_rate'] * 100:>9.1f}%{m['score']:>10.2f}"
        )
    if not report["modules"]:
        lines.append("No test modules found in tests/.")
    lines.append("-" * 64)
    lines.append(
        f"{'TOTAL':<24}{report['total_passed']:>8}{report['total_tests']:>8}"
        f"{'':>10}{report['total_score']:>10.2f}"
    )
    lines.append("=" * 64)
    for m in report["modules"]:
        for test_id in m["failed_tests"]:
            lines.append(f"FAILED: {test_id}")
    return "\n".join(lines)


def save_report(report: dict, employee_id: str, name: str, output_dir: str = SCORES_DIR) -> str:
    """Archive the report as JSON, tagged with identity and timestamp."""
    os.makedirs(output_dir, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    safe_id = "".join(c for c in employee_id if c.isalnum() or c in "-_") or "anonymous"
    path = os.path.join(output_dir, f"{safe_id}_{stamp}.json")
    payload = dict(report, employee_id=employee_id, name=name,
                   timestamp=time.strftime("%Y-%m-%d %H:%M:%S"))
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)
    return path


def run_scoring(employee_id: str = "anonymous", name: str = "unknown",
                tests_dir: str = TESTS_DIR, output_dir: str = SCORES_DIR) -> dict:
    """Compute, print and archive the score report. Returns the report dict."""
    report = compute_scores(tests_dir)
    print(format_report(report, employee_id, name))
    path = save_report(report, employee_id, name, output_dir)
    print(f"Report saved to: {path}")
    return report
