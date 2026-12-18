"""Local scoring: runs per-module unit tests and reports pass rates and scores."""

import io
import json
import os
import sys
import unittest
from datetime import datetime

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_TESTS_DIR = os.path.abspath(os.path.join(SRC_DIR, "..", "tests"))

if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

# Each functional module maps to a test file tests/test_<module>.py
MODULES = [
    "comparison",
    "filtering",
    "adder",
    "unique",
    "recursive",
    "mapping",
]


def run_module_tests(module, tests_dir=DEFAULT_TESTS_DIR):
    """Run the tests of one module and return a summary dict."""
    loader = unittest.TestLoader()
    suite = loader.discover(
        start_dir=tests_dir,
        pattern=f"test_{module}.py",
        top_level_dir=tests_dir,
    )
    stream = io.StringIO()
    result = unittest.TextTestRunner(stream=stream, verbosity=0).run(suite)

    total = result.testsRun
    failed = len(result.failures) + len(result.errors)
    passed = total - failed
    pass_rate = (passed / total) if total else 0.0
    return {
        "module": module,
        "total": total,
        "passed": passed,
        "failed": failed,
        "pass_rate": round(pass_rate, 4),
        "score": round(pass_rate * 100, 2),
        "found_tests": total > 0,
    }


def run_scoring(user_id="unknown", user_name="unknown", tests_dir=DEFAULT_TESTS_DIR,
                output=None, verbose=True):
    """Run all module tests, compute scores and optionally write a JSON report.

    Total score is the equal-weighted average of module scores (0-100).
    Returns the report dictionary.
    """
    modules = [run_module_tests(m, tests_dir) for m in MODULES]
    total_score = round(sum(m["score"] for m in modules) / len(modules), 2) if modules else 0.0

    report = {
        "user_id": user_id,
        "user_name": user_name,
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "modules": modules,
        "total_score": total_score,
    }

    if verbose:
        print("=" * 60)
        print(f"Scoring report for {user_name} ({user_id})")
        print("-" * 60)
        print(f"{'Module':<14}{'Total':>8}{'Passed':>8}{'Failed':>8}{'Score':>10}")
        for m in modules:
            note = "" if m["found_tests"] else "  (no tests found)"
            print(f"{m['module']:<14}{m['total']:>8}{m['passed']:>8}"
                  f"{m['failed']:>8}{m['score']:>9.2f}%{note}")
        print("-" * 60)
        print(f"Total score: {total_score:.2f} / 100")
        print("=" * 60)

    if output:
        directory = os.path.dirname(os.path.abspath(output))
        os.makedirs(directory, exist_ok=True)
        with open(output, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2, ensure_ascii=False)
        if verbose:
            print(f"Report written to {output}")

    return report


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Run module tests and compute scores.")
    parser.add_argument("--user-id", default="unknown", help="Employee ID or identifier")
    parser.add_argument("--user-name", default="unknown", help="Name of the submitter")
    parser.add_argument("--output", default=None, help="Path to write a JSON report")
    args = parser.parse_args()
    result_report = run_scoring(args.user_id, args.user_name, output=args.output)
    sys.exit(0 if result_report["total_score"] == 100 else 1)
