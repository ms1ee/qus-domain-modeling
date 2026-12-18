"""Local scoring: runs test modules in tests/ and reports pass rates."""

import importlib.util
import io
import json
import os
import re
import sys
import unittest
from datetime import datetime

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(PROJECT_ROOT, "src")
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")
REPORT_DIR = os.path.join(PROJECT_ROOT, "reports")


def ensure_src_on_path():
    if SRC_DIR not in sys.path:
        sys.path.insert(0, SRC_DIR)


def discover_test_files(tests_dir=TESTS_DIR):
    if not os.path.isdir(tests_dir):
        return []
    return sorted(
        os.path.join(tests_dir, name)
        for name in os.listdir(tests_dir)
        if name.startswith("test_") and name.endswith(".py")
    )


def _load_module(path):
    module_name = os.path.splitext(os.path.basename(path))[0]
    spec = importlib.util.spec_from_file_location(module_name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run_module_tests(path):
    """Run all tests in one test file and return a result dict."""
    base = os.path.splitext(os.path.basename(path))[0]
    module_name = re.sub(r"^test_", "", base)
    result = {
        "module": module_name,
        "file": os.path.relpath(path, PROJECT_ROOT),
        "total": 0,
        "passed": 0,
        "failed": 0,
        "errors": 0,
        "skipped": 0,
        "pass_rate": 0.0,
        "load_error": None,
    }
    try:
        module = _load_module(path)
    except Exception as exc:  # module failed to import
        result["load_error"] = f"{type(exc).__name__}: {exc}"
        result["total"] = 1
        result["errors"] = 1
        return result

    loader = unittest.TestLoader()
    suite = loader.loadTestsFromModule(module)
    runner = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0)
    run = runner.run(suite)

    total = run.testsRun
    failed = len(run.failures)
    errors = len(run.errors)
    skipped = len(run.skipped)
    passed = max(total - failed - errors - skipped, 0)

    result.update(
        total=total,
        passed=passed,
        failed=failed,
        errors=errors,
        skipped=skipped,
        pass_rate=round(passed / total * 100, 2) if total else 0.0,
    )
    return result


def compute_scores(test_files=None):
    """Run all test files and compute per-module pass rates and total score."""
    ensure_src_on_path()
    if test_files is None:
        test_files = discover_test_files()
    modules = [run_module_tests(path) for path in test_files]
    if modules:
        total_score = round(sum(m["pass_rate"] for m in modules) / len(modules), 2)
    else:
        total_score = 0.0
    total_tests = sum(m["total"] for m in modules)
    total_passed = sum(m["passed"] for m in modules)
    return {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "modules": modules,
        "total_tests": total_tests,
        "total_passed": total_passed,
        "total_score": total_score,
    }


def format_report(report, user_id=None, name=None):
    lines = []
    lines.append("=" * 60)
    lines.append("Local Score Report")
    lines.append("=" * 60)
    lines.append(f"Employee ID : {user_id or '-'}")
    lines.append(f"Name        : {name or '-'}")
    lines.append(f"Generated   : {report['generated_at']}")
    lines.append("-" * 60)
    lines.append(f"{'Module':<20}{'Total':>8}{'Passed':>8}{'Failed':>8}{'Errors':>8}{'Rate(%)':>10}")
    for m in report["modules"]:
        lines.append(
            f"{m['module']:<20}{m['total']:>8}{m['passed']:>8}{m['failed']:>8}"
            f"{m['errors']:>8}{m['pass_rate']:>10.2f}"
        )
        if m["load_error"]:
            lines.append(f"    load error: {m['load_error']}")
    lines.append("-" * 60)
    lines.append(f"Total tests : {report['total_tests']}")
    lines.append(f"Total passed: {report['total_passed']}")
    lines.append(f"TOTAL SCORE : {report['total_score']:.2f} / 100")
    lines.append("=" * 60)
    return "\n".join(lines)


def _safe(text):
    return re.sub(r"[^A-Za-z0-9_-]+", "_", str(text)) if text else "anonymous"


def save_report(report, user_id=None, name=None, out_dir=REPORT_DIR):
    os.makedirs(out_dir, exist_ok=True)
    filename = f"score_{_safe(user_id)}_{_safe(name)}_{datetime.now():%Y%m%d_%H%M%S}.json"
    path = os.path.join(out_dir, filename)
    payload = dict(report, user_id=user_id, name=name)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)
    return path


def run_scoring(user_id=None, name=None, write_report=True, out=print):
    """Run scoring, print the report, optionally save it, and return the report."""
    report = compute_scores()
    out(format_report(report, user_id, name))
    if write_report:
        path = save_report(report, user_id, name)
        out(f"Report saved to: {os.path.relpath(path, PROJECT_ROOT)}")
    return report


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Run tests and compute local score.")
    parser.add_argument("--id", dest="user_id", default=None, help="Employee ID")
    parser.add_argument("--name", dest="name", default=None, help="Employee name")
    parser.add_argument("--no-save", action="store_true", help="Do not write JSON report")
    args = parser.parse_args()
    run_scoring(args.user_id, args.name, write_report=not args.no_save)
