"""Local scoring: runs each test module in tests/ and computes pass rates."""

import importlib.util
import io
import sys
import unittest
from datetime import datetime
from pathlib import Path


def _load_module(path):
    module_name = f"_score_{path.stem}"
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load test file {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _run_test_file(path):
    result_info = {
        "module": path.stem,
        "file": path.name,
        "total": 0,
        "passed": 0,
        "failed": 0,
        "pass_rate": 0.0,
        "error": None,
    }
    try:
        module = _load_module(path)
        suite = unittest.defaultTestLoader.loadTestsFromModule(module)
    except Exception as exc:  # report load problems as a zero score
        result_info["error"] = f"{type(exc).__name__}: {exc}"
        return result_info

    runner = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0)
    outcome = runner.run(suite)
    total = outcome.testsRun
    failed = len(outcome.failures) + len(outcome.errors)
    passed = max(total - failed, 0)
    result_info.update(
        {
            "total": total,
            "passed": passed,
            "failed": failed,
            "pass_rate": (passed / total) if total else 0.0,
        }
    )
    return result_info


def run_scoring(tests_dir, src_dir, employee_id=None, name=None):
    """Run all tests/test_*.py modules and build a score report.

    Args:
        tests_dir: directory containing the test files.
        src_dir: directory containing the implementation (added to sys.path).
        employee_id: optional identity marker.
        name: optional user name.

    Returns:
        A dict with identity, timestamp, per-module results, and total_score
        (0-100, the average module pass rate as a percentage).
    """
    tests_dir = Path(tests_dir)
    src_dir = str(Path(src_dir).resolve())
    if src_dir not in sys.path:
        sys.path.insert(0, src_dir)

    test_files = sorted(tests_dir.glob("test_*.py")) if tests_dir.is_dir() else []
    modules = [_run_test_file(path) for path in test_files]

    if modules:
        total_score = sum(m["pass_rate"] for m in modules) / len(modules) * 100.0
    else:
        total_score = 0.0

    total_tests = sum(m["total"] for m in modules)
    total_passed = sum(m["passed"] for m in modules)

    return {
        "employee_id": employee_id,
        "name": name,
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "modules": modules,
        "total_tests": total_tests,
        "total_passed": total_passed,
        "total_score": round(total_score, 2),
    }


def format_report(report):
    """Return a human-readable text version of a score report."""
    lines = []
    lines.append("=" * 60)
    lines.append("Score Report")
    lines.append(f"Employee ID : {report.get('employee_id') or '-'}")
    lines.append(f"Name        : {report.get('name') or '-'}")
    lines.append(f"Timestamp   : {report.get('timestamp')}")
    lines.append("-" * 60)
    lines.append(f"{'Module':<20}{'Passed':>8}{'Total':>8}{'Rate':>10}")
    for m in report["modules"]:
        rate = f"{m['pass_rate'] * 100:.1f}%"
        lines.append(f"{m['module']:<20}{m['passed']:>8}{m['total']:>8}{rate:>10}")
        if m["error"]:
            lines.append(f"  ! load error: {m['error']}")
    if not report["modules"]:
        lines.append("No test modules found.")
    lines.append("-" * 60)
    lines.append(
        f"Total: {report['total_passed']}/{report['total_tests']} tests passed"
    )
    lines.append(f"TOTAL SCORE: {report['total_score']:.2f} / 100")
    lines.append("=" * 60)
    return "\n".join(lines)
