"""Local score feedback: runs unit tests per module and reports pass rates."""

import io
import json
import os
import sys
import unittest
from datetime import datetime

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(SRC_DIR)
TESTS_DIR = os.path.join(ROOT_DIR, "tests")
REPORTS_DIR = os.path.join(ROOT_DIR, "reports")

if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

# (test key, display name); test file is tests/test_<key>.py
MODULES = [
    ("comparator", "Numeric Comparator"),
    ("filters", "Conditional Filter"),
    ("adder", "Dynamic Adder Generator"),
    ("unique", "Unique List Extractor"),
    ("replacer", "Recursive Replacer"),
    ("mapper", "Batch Mapper & Replacer"),
]


def run_all_tests(verbosity=2):
    """Run the whole tests/ directory. Returns True if all tests passed."""
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=TESTS_DIR, pattern="test_*.py",
                            top_level_dir=TESTS_DIR)
    runner = unittest.TextTestRunner(verbosity=verbosity)
    result = runner.run(suite)
    return result.wasSuccessful()


def run_module_tests(key):
    """Run the tests of one module and return its statistics."""
    path = os.path.join(TESTS_DIR, f"test_{key}.py")
    if not os.path.isfile(path):
        return {"total": 0, "passed": 0, "failed": 0, "skipped": 0,
                "pass_rate": 0.0, "status": "missing"}

    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=TESTS_DIR, pattern=f"test_{key}.py",
                            top_level_dir=TESTS_DIR)
    stream = io.StringIO()
    result = unittest.TextTestRunner(stream=stream, verbosity=0).run(suite)

    total = result.testsRun
    failed = len(result.failures) + len(result.errors)
    skipped = len(result.skipped)
    passed = total - failed - skipped
    pass_rate = passed / total if total else 0.0
    return {
        "total": total,
        "passed": passed,
        "failed": failed,
        "skipped": skipped,
        "pass_rate": round(pass_rate, 4),
        "status": "ok" if total else "no tests",
    }


def compute_scores():
    """Compute per-module scores (0-100) and the total score."""
    modules = {}
    for key, display in MODULES:
        stats = run_module_tests(key)
        stats["name"] = display
        stats["score"] = round(stats["pass_rate"] * 100, 2)
        modules[key] = stats

    total_score = round(
        sum(m["score"] for m in modules.values()) / len(modules), 2
    ) if modules else 0.0
    return modules, total_score


def _safe_name(text):
    return "".join(c if c.isalnum() or c in "-_" else "_" for c in str(text))


def run_scoring(user_id="anonymous", name="anonymous", output_dir=None):
    """Compute scores, print a report, archive it as JSON, and return the report dict."""
    modules, total_score = compute_scores()
    timestamp = datetime.now().isoformat(timespec="seconds")
    report = {
        "user_id": user_id,
        "name": name,
        "timestamp": timestamp,
        "modules": modules,
        "total_score": total_score,
    }

    print("=" * 66)
    print(f"Score report for {name} (ID: {user_id})  {timestamp}")
    print("=" * 66)
    print(f"{'Module':<30}{'Passed':>8}{'Total':>8}{'Score':>10}")
    print("-" * 66)
    for key, _ in MODULES:
        m = modules[key]
        print(f"{m['name']:<30}{m['passed']:>8}{m['total']:>8}{m['score']:>10.2f}")
    print("-" * 66)
    print(f"{'TOTAL SCORE':<46}{total_score:>20.2f}")
    print("=" * 66)

    target_dir = output_dir or REPORTS_DIR
    os.makedirs(target_dir, exist_ok=True)
    filename = f"{_safe_name(user_id)}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    path = os.path.join(target_dir, filename)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2, ensure_ascii=False)
    print(f"Report archived to: {path}")
    return report


if __name__ == "__main__":
    run_scoring()
