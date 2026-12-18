"""Local scoring: runs unit tests per module and computes pass rates and total score."""

import importlib.util
import io
import json
import os
import sys
import time
import unittest

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")


def _ensure_src_on_path():
    if SRC_DIR not in sys.path:
        sys.path.insert(0, SRC_DIR)


def discover_test_files(tests_dir=TESTS_DIR):
    """Return sorted paths of ``test_*.py`` files in ``tests_dir``."""
    if not os.path.isdir(tests_dir):
        return []
    return sorted(
        os.path.join(tests_dir, name)
        for name in os.listdir(tests_dir)
        if name.startswith("test_") and name.endswith(".py")
    )


def _load_module(path):
    module_name = "tests_" + os.path.splitext(os.path.basename(path))[0]
    spec = importlib.util.spec_from_file_location(module_name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run_module_tests(path):
    """Run the tests in one test file and return its statistics."""
    _ensure_src_on_path()
    module_name = os.path.splitext(os.path.basename(path))[0]
    if module_name.startswith("test_"):
        module_name = module_name[len("test_"):]

    try:
        module = _load_module(path)
    except Exception as exc:  # import error counts as a failed module
        return {
            "module": module_name,
            "total": 1,
            "passed": 0,
            "failed": 1,
            "skipped": 0,
            "score": 0.0,
            "error": f"{type(exc).__name__}: {exc}",
        }

    suite = unittest.defaultTestLoader.loadTestsFromModule(module)
    stream = io.StringIO()
    result = unittest.TextTestRunner(stream=stream, verbosity=0).run(suite)

    total = result.testsRun
    failed = len(result.failures) + len(result.errors)
    skipped = len(result.skipped)
    passed = max(total - failed - skipped, 0)
    score = round(passed / total * 100, 2) if total else 0.0

    return {
        "module": module_name,
        "total": total,
        "passed": passed,
        "failed": failed,
        "skipped": skipped,
        "score": score,
    }


def evaluate(tests_dir=TESTS_DIR):
    """Run all test files and return the per-module results and total score."""
    modules = [run_module_tests(path) for path in discover_test_files(tests_dir)]
    scores = [m["score"] for m in modules]
    total_score = round(sum(scores) / len(scores), 2) if scores else 0.0
    return {
        "modules": modules,
        "total_score": total_score,
    }


def format_report(summary, user_id=None, name=None):
    """Build a human-readable text report."""
    lines = []
    lines.append("=" * 60)
    lines.append("Test Score Report")
    if user_id:
        lines.append(f"User ID : {user_id}")
    if name:
        lines.append(f"Name    : {name}")
    lines.append("=" * 60)
    lines.append(f"{'Module':<20}{'Total':>8}{'Passed':>8}{'Failed':>8}{'Skip':>6}{'Score':>10}")
    lines.append("-" * 60)
    for m in summary["modules"]:
        lines.append(
            f"{m['module']:<20}{m['total']:>8}{m['passed']:>8}"
            f"{m['failed']:>8}{m['skipped']:>6}{m['score']:>9.2f}%"
        )
        if m.get("error"):
            lines.append(f"    error: {m['error']}")
    if not summary["modules"]:
        lines.append("No test files found.")
    lines.append("-" * 60)
    lines.append(f"Total score: {summary['total_score']:.2f} / 100")
    lines.append("=" * 60)
    return "\n".join(lines)


def build_report_payload(summary, user_id=None, name=None):
    """Return a JSON-serializable dictionary for archiving."""
    return {
        "user_id": user_id,
        "name": name,
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "total_score": summary["total_score"],
        "modules": summary["modules"],
    }


def write_json_report(payload, path):
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)


def all_passed(summary):
    """True when every test in every module passed."""
    return all(m["failed"] == 0 and m["total"] > 0 for m in summary["modules"]) \
        and bool(summary["modules"])
