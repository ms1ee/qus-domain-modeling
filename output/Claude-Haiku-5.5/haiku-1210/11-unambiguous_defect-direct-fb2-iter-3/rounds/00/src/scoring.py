"""Local scoring: runs per-module unit tests and reports pass rates."""

import importlib.util
import io
import json
import os
import sys
import unittest
from datetime import datetime, timezone

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")

EXPECTED_MODULES = ("numeric", "collections_ops", "replacement")


def _ensure_src_on_path():
    if SRC_DIR not in sys.path:
        sys.path.insert(0, SRC_DIR)


def discover_modules():
    """Return module names: expected ones first, then any extra test_*.py found."""
    names = list(EXPECTED_MODULES)
    if os.path.isdir(TESTS_DIR):
        for filename in sorted(os.listdir(TESTS_DIR)):
            if filename.startswith("test_") and filename.endswith(".py"):
                name = filename[len("test_"):-len(".py")]
                if name not in names:
                    names.append(name)
    return names


def run_module_tests(name):
    """Run the tests for one module and return its score information."""
    _ensure_src_on_path()
    path = os.path.join(TESTS_DIR, f"test_{name}.py")
    info = {
        "module": name,
        "total": 0,
        "passed": 0,
        "failed": 0,
        "errors": 0,
        "skipped": 0,
        "score": 0.0,
        "note": "",
    }
    if not os.path.isfile(path):
        info["note"] = "test file not found"
        return info

    try:
        spec = importlib.util.spec_from_file_location(f"tests_{name}", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        suite = unittest.defaultTestLoader.loadTestsFromModule(module)
    except Exception as exc:  # noqa: BLE001 - report any load problem
        info["note"] = f"failed to load tests: {exc}"
        return info

    stream = io.StringIO()
    runner = unittest.TextTestRunner(stream=stream, verbosity=0)
    result = runner.run(suite)

    total = result.testsRun
    failed = len(result.failures)
    errors = len(result.errors)
    skipped = len(result.skipped)
    passed = max(total - failed - errors - skipped, 0)

    info.update(
        {
            "total": total,
            "passed": passed,
            "failed": failed,
            "errors": errors,
            "skipped": skipped,
            "score": round(passed / total * 100, 2) if total else 0.0,
        }
    )
    return info


def run_scoring(identity=None, report_path=None):
    """Run all module tests, compute scores, optionally write a JSON report."""
    modules = [run_module_tests(name) for name in discover_modules()]
    total_score = (
        round(sum(m["score"] for m in modules) / len(modules), 2) if modules else 0.0
    )
    report = {
        "identity": identity or {},
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "modules": modules,
        "total_score": total_score,
    }
    if report_path:
        directory = os.path.dirname(os.path.abspath(report_path))
        os.makedirs(directory, exist_ok=True)
        with open(report_path, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2, ensure_ascii=False)
    return report


def print_report(report):
    """Print a human-readable score table."""
    identity = report.get("identity") or {}
    print("=" * 60)
    print("Score Report")
    if identity.get("user_id"):
        print(f"Employee ID : {identity['user_id']}")
    if identity.get("name"):
        print(f"Name        : {identity['name']}")
    print(f"Timestamp   : {report.get('timestamp')}")
    print("-" * 60)
    print(f"{'Module':<20}{'Total':>8}{'Passed':>8}{'Failed':>8}{'Score':>10}")
    for m in report["modules"]:
        line = (
            f"{m['module']:<20}{m['total']:>8}{m['passed']:>8}"
            f"{m['failed'] + m['errors']:>8}{m['score']:>9.2f}%"
        )
        print(line)
        if m["note"]:
            print(f"    note: {m['note']}")
    print("-" * 60)
    print(f"Total score : {report['total_score']:.2f} / 100")
    print("=" * 60)
