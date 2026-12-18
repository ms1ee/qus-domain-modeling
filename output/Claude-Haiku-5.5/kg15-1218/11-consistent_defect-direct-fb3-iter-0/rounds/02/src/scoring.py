"""Local scoring: runs the unit tests in tests/ and computes per-module scores."""

import datetime
import importlib.util
import io
import json
import os
import sys
import unittest

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")

if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

TOTAL_SCORE = 100.0


def _load_module_suite(loader, path, module_name):
    spec = importlib.util.spec_from_file_location(module_name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return loader.loadTestsFromModule(module)


def evaluate(tests_dir=TESTS_DIR):
    """Run every tests/test_*.py file, grouped by file (module).

    Each module receives an equal share of TOTAL_SCORE, multiplied by its
    pass rate. Returns a list of per-module result dicts.
    """
    loader = unittest.TestLoader()
    if not os.path.isdir(tests_dir):
        return []
    files = sorted(
        f for f in os.listdir(tests_dir)
        if f.startswith("test_") and f.endswith(".py")
    )
    results = []
    for fname in files:
        module_name = os.path.splitext(fname)[0]
        display = module_name[len("test_"):]
        path = os.path.join(tests_dir, fname)
        error = None
        try:
            suite = _load_module_suite(loader, path, module_name)
        except Exception as exc:  # import error counts as a failed module
            suite = None
            error = f"{type(exc).__name__}: {exc}"

        if suite is None:
            results.append({
                "module": display, "tests": 0, "passed": 0, "failed": 0,
                "pass_rate": 0.0, "error": error,
            })
            continue

        stream = io.StringIO()
        runner = unittest.TextTestRunner(stream=stream, verbosity=0)
        outcome = runner.run(suite)
        total = outcome.testsRun
        failed = len(outcome.failures) + len(outcome.errors)
        skipped = len(outcome.skipped)
        passed = max(total - failed - skipped, 0)
        rate = (passed / total) if total else 0.0
        results.append({
            "module": display, "tests": total, "passed": passed,
            "failed": failed, "pass_rate": rate, "error": None,
        })
    return results


def compute_scores(results):
    """Attach a score to each module result and return the total score."""
    if not results:
        return 0.0
    weight = TOTAL_SCORE / len(results)
    total = 0.0
    for item in results:
        item["score"] = round(item["pass_rate"] * weight, 2)
        total += item["score"]
    return round(total, 2)


def run_scoring(user_id="anonymous", name="", report_path=None, tests_dir=TESTS_DIR, out=None):
    """Run tests, print a score table, optionally write a JSON report.

    Returns the report dictionary.
    """
    out = out or sys.stdout
    results = evaluate(tests_dir)
    total = compute_scores(results)
    report = {
        "user_id": user_id,
        "name": name,
        "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
        "modules": results,
        "total_score": total,
        "max_score": TOTAL_SCORE,
    }

    print("=" * 64, file=out)
    print(f"Score report for: {user_id} {name}".rstrip(), file=out)
    print("-" * 64, file=out)
    print(f"{'Module':<20}{'Tests':>8}{'Passed':>8}{'Failed':>8}{'Rate':>9}{'Score':>9}", file=out)
    for item in results:
        print(
            f"{item['module']:<20}{item['tests']:>8}{item['passed']:>8}"
            f"{item['failed']:>8}{item['pass_rate'] * 100:>8.1f}%{item['score']:>9.2f}",
            file=out,
        )
        if item.get("error"):
            print(f"    error: {item['error']}", file=out)
    print("-" * 64, file=out)
    print(f"Total score: {total:.2f} / {TOTAL_SCORE:.0f}", file=out)
    print("=" * 64, file=out)

    if report_path:
        with open(report_path, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2, ensure_ascii=False)
        print(f"Report written to {report_path}", file=out)
    return report
