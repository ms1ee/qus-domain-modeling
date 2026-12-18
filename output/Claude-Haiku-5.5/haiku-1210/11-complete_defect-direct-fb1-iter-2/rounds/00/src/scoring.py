"""Local scoring: runs each module's unit tests and computes pass rates and scores."""

import glob
import importlib
import json
import os
import re
import sys
import time
import unittest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(PROJECT_ROOT, "src")
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")
REPORTS_DIR = os.path.join(PROJECT_ROOT, "reports")


def ensure_import_path():
    """Make ``utils`` (under src/) and the project root importable."""
    for path in (SRC_DIR, PROJECT_ROOT):
        if path not in sys.path:
            sys.path.insert(0, path)


def discover_test_files():
    """Return sorted list of test files tests/test_*.py."""
    return sorted(glob.glob(os.path.join(TESTS_DIR, "test_*.py")))


def module_name_from_file(path):
    stem = os.path.splitext(os.path.basename(path))[0]
    if stem.startswith("test_"):
        stem = stem[len("test_"):]
    return stem


def run_test_file(path):
    """Run a single test file and return its statistics."""
    ensure_import_path()
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=TESTS_DIR, pattern=os.path.basename(path))
    result = unittest.TestResult()
    suite.run(result)

    total = result.testsRun
    failed = len(result.failures)
    errors = len(result.errors)
    skipped = len(result.skipped)
    passed = max(total - failed - errors - skipped, 0)
    pass_rate = (passed / total) if total else 0.0

    return {
        "module": module_name_from_file(path),
        "file": os.path.relpath(path, PROJECT_ROOT),
        "total": total,
        "passed": passed,
        "failed": failed,
        "errors": errors,
        "skipped": skipped,
        "pass_rate": round(pass_rate, 4),
        "score": round(pass_rate * 100, 2),
    }


def run_scoring(user_id="anonymous", name="", save=True):
    """Run all module tests and build a scoring report."""
    modules = [run_test_file(p) for p in discover_test_files()]
    if modules:
        total_score = round(sum(m["score"] for m in modules) / len(modules), 2)
    else:
        total_score = 0.0

    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    report = {
        "user_id": user_id,
        "name": name,
        "timestamp": timestamp,
        "modules": modules,
        "total_score": total_score,
        "report_path": None,
    }

    if save:
        report["report_path"] = _save_report(report)
    return report


def _save_report(report):
    os.makedirs(REPORTS_DIR, exist_ok=True)
    safe_id = re.sub(r"[^A-Za-z0-9_-]+", "_", str(report["user_id"])) or "anonymous"
    stamp = time.strftime("%Y%m%d_%H%M%S")
    path = os.path.join(REPORTS_DIR, f"{safe_id}_{stamp}.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
    return path


def format_report(report):
    """Return a human-readable text representation of a report."""
    lines = []
    lines.append("=== Score Report ===")
    lines.append(f"User ID   : {report['user_id']}")
    if report.get("name"):
        lines.append(f"Name      : {report['name']}")
    lines.append(f"Timestamp : {report['timestamp']}")
    lines.append("")
    header = f"{'Module':<20}{'Total':>8}{'Passed':>8}{'Failed':>8}{'Errors':>8}{'Skipped':>9}{'PassRate':>10}{'Score':>9}"
    lines.append(header)
    lines.append("-" * len(header))
    for m in report["modules"]:
        lines.append(
            f"{m['module']:<20}{m['total']:>8}{m['passed']:>8}{m['failed']:>8}"
            f"{m['errors']:>8}{m['skipped']:>9}{m['pass_rate'] * 100:>9.1f}%{m['score']:>9.2f}"
        )
    if not report["modules"]:
        lines.append("(no test modules found in tests/)")
    lines.append("-" * len(header))
    lines.append(f"Total Score: {report['total_score']:.2f} / 100")
    return "\n".join(lines)
