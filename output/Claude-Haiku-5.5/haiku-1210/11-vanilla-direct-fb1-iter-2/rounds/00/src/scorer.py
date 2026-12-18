"""Local scoring: runs unit tests in tests/ and reports per-module pass rates."""

import io
import json
import os
import re
import sys
import unittest
from datetime import datetime

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")
REPORT_DIR = os.path.join(PROJECT_ROOT, "reports")

MODULE_LABELS = {
    "utils": "Data Processing Module",
}


def _ensure_import_paths():
    """Make both project root (for `src.*`) and src/ (for bare `utils`) importable."""
    for path in (SRC_DIR, PROJECT_ROOT):
        if path not in sys.path:
            sys.path.insert(0, path)


def discover_test_files(tests_dir=TESTS_DIR):
    """Return sorted names of test_*.py files in tests_dir."""
    if not os.path.isdir(tests_dir):
        return []
    return sorted(
        name for name in os.listdir(tests_dir)
        if name.startswith("test_") and name.endswith(".py")
    )


def _module_label(file_name):
    stem = file_name[len("test_"):-len(".py")]
    return MODULE_LABELS.get(stem, stem)


def run_test_file(file_name, tests_dir=TESTS_DIR):
    """Run one test file and return its statistics as a dict."""
    loader = unittest.TestLoader()
    try:
        suite = loader.discover(start_dir=tests_dir, pattern=file_name, top_level_dir=tests_dir)
    except Exception as exc:  # pragma: no cover - defensive
        return {
            "module": _module_label(file_name),
            "file": file_name,
            "total": 1,
            "passed": 0,
            "failed": 1,
            "skipped": 0,
            "score": 0.0,
            "error": str(exc),
        }
    stream = io.StringIO()
    runner = unittest.TextTestRunner(stream=stream, verbosity=0)
    result = runner.run(suite)
    total = result.testsRun
    failed = len(result.failures) + len(result.errors)
    skipped = len(result.skipped)
    passed = max(total - failed - skipped, 0)
    score = round(passed / total * 100, 2) if total else 0.0
    return {
        "module": _module_label(file_name),
        "file": file_name,
        "total": total,
        "passed": passed,
        "failed": failed,
        "skipped": skipped,
        "score": score,
        "error": None,
    }


def run_scoring(user_id="anonymous", name="anonymous", tests_dir=TESTS_DIR,
                report_dir=REPORT_DIR, verbose=True):
    """Run all module tests, print a score report and optionally write JSON.

    The total score is the mean of module scores (each module weighted equally).
    Returns a dict with the full result; result["all_passed"] is True only when
    there is at least one test and none failed.
    """
    _ensure_import_paths()
    files = discover_test_files(tests_dir)
    modules = [run_test_file(f, tests_dir) for f in files]

    total_tests = sum(m["total"] for m in modules)
    total_passed = sum(m["passed"] for m in modules)
    total_failed = sum(m["failed"] for m in modules)
    total_score = round(sum(m["score"] for m in modules) / len(modules), 2) if modules else 0.0
    all_passed = bool(modules) and total_failed == 0 and total_passed == total_tests

    result = {
        "user_id": user_id,
        "name": name,
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "modules": modules,
        "total_tests": total_tests,
        "total_passed": total_passed,
        "total_failed": total_failed,
        "total_score": total_score,
        "all_passed": all_passed,
    }

    if verbose:
        print_report(result)

    if report_dir:
        os.makedirs(report_dir, exist_ok=True)
        safe_id = re.sub(r"[^A-Za-z0-9_.-]", "_", str(user_id)) or "anonymous"
        path = os.path.join(report_dir, f"score_{safe_id}.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(result, fh, indent=2, ensure_ascii=False)
        result["report_path"] = path
        if verbose:
            print(f"Report written to: {path}")

    return result


def print_report(result):
    print("=" * 64)
    print("Local Score Report")
    print(f"Submitted by : {result['name']} (ID: {result['user_id']})")
    print(f"Timestamp    : {result['timestamp']}")
    print("-" * 64)
    if not result["modules"]:
        print("No test files found in tests/.")
    for m in result["modules"]:
        print(f"[{m['module']}] file={m['file']}")
        print(f"    total={m['total']} passed={m['passed']} "
              f"failed={m['failed']} skipped={m['skipped']} score={m['score']:.2f}")
        if m["error"]:
            print(f"    error: {m['error']}")
    print("-" * 64)
    print(f"Total tests  : {result['total_tests']}")
    print(f"Total passed : {result['total_passed']}")
    print(f"Total failed : {result['total_failed']}")
    print(f"TOTAL SCORE  : {result['total_score']:.2f} / 100")
    print("=" * 64)
