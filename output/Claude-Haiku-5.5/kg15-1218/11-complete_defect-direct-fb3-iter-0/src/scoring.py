"""Local score feedback and reporting.

Runs the unit tests in the tests/ directory module by module, computes
per-module pass rates and an overall total score (0-100), and prints or
saves a detailed report.

Usage:
    python -m src.scoring [--tests-dir DIR] [--user-id ID] [--name NAME] [--json PATH]
"""

import argparse
import datetime
import io
import json
import os
import sys
import unittest

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT = os.path.dirname(_SRC_DIR)
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

DEFAULT_TESTS_DIR = os.path.join(_PROJECT_ROOT, "tests")


def discover_test_files(tests_dir):
    """Return sorted names of test files (test_*.py) in tests_dir."""
    if not os.path.isdir(tests_dir):
        return []
    return sorted(
        name
        for name in os.listdir(tests_dir)
        if name.startswith("test_") and name.endswith(".py")
    )


def _run_module(loader, tests_dir, file_name):
    """Run tests from one test file and return its statistics."""
    suite = loader.discover(start_dir=tests_dir, pattern=file_name)
    result = unittest.TestResult()
    stream = io.StringIO()
    runner = unittest.TextTestRunner(stream=stream, verbosity=0)
    runner.resultclass = unittest.TextTestResult
    suite.run(result)

    total = result.testsRun
    failed = len(result.failures) + len(result.errors)
    skipped = len(result.skipped)
    passed = max(total - failed - skipped, 0)
    pass_rate = (passed / total * 100.0) if total else 0.0
    return {
        "module": file_name[:-3],
        "file": file_name,
        "total": total,
        "passed": passed,
        "failed": failed,
        "skipped": skipped,
        "pass_rate": round(pass_rate, 2),
        "failures": [
            {"test": str(test), "traceback": trace}
            for test, trace in list(result.failures) + list(result.errors)
        ],
    }


def score_tests(tests_dir=DEFAULT_TESTS_DIR, user_id=None, name=None):
    """Run all test modules and compute scores.

    Each module receives an equal share of the 100-point total score, and
    its share is scaled by its pass rate.

    Returns a dict with identity info, per-module details, and total score.
    """
    loader = unittest.TestLoader()
    files = discover_test_files(tests_dir)
    modules = [_run_module(loader, tests_dir, f) for f in files]

    weight = (100.0 / len(modules)) if modules else 0.0
    for module in modules:
        module["weight"] = round(weight, 2)
        module["score"] = round(module["pass_rate"] * weight / 100.0, 2)

    total_score = round(sum(m["score"] for m in modules), 2)
    total_tests = sum(m["total"] for m in modules)
    total_passed = sum(m["passed"] for m in modules)

    return {
        "user_id": user_id,
        "name": name,
        "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
        "modules": modules,
        "total_tests": total_tests,
        "total_passed": total_passed,
        "total_score": total_score,
    }


def format_report(report):
    """Build a human-readable text report from a score_tests() result."""
    lines = []
    lines.append("=" * 60)
    lines.append("Local Score Report")
    lines.append("=" * 60)
    lines.append(f"User ID   : {report.get('user_id') or '-'}")
    lines.append(f"Name      : {report.get('name') or '-'}")
    lines.append(f"Timestamp : {report.get('timestamp')}")
    lines.append("-" * 60)
    if not report["modules"]:
        lines.append("No test modules found.")
    for module in report["modules"]:
        lines.append(
            f"[{module['module']}] tests={module['total']} "
            f"passed={module['passed']} failed={module['failed']} "
            f"skipped={module['skipped']} pass_rate={module['pass_rate']:.2f}% "
            f"score={module['score']:.2f}/{module['weight']:.2f}"
        )
        for failure in module["failures"]:
            lines.append(f"    FAIL: {failure['test']}")
    lines.append("-" * 60)
    lines.append(
        f"Total: {report['total_passed']}/{report['total_tests']} tests passed"
    )
    lines.append(f"TOTAL SCORE: {report['total_score']:.2f} / 100")
    lines.append("=" * 60)
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run tests and compute local score.")
    parser.add_argument("--tests-dir", default=DEFAULT_TESTS_DIR, help="Directory containing test_*.py files")
    parser.add_argument("--user-id", default=None, help="Employee ID or other identifier")
    parser.add_argument("--name", default=None, help="User name")
    parser.add_argument("--json", dest="json_path", default=None, help="Path to save the JSON report")
    args = parser.parse_args(argv)

    report = score_tests(args.tests_dir, user_id=args.user_id, name=args.name)
    print(format_report(report))

    if args.json_path:
        directory = os.path.dirname(os.path.abspath(args.json_path))
        os.makedirs(directory, exist_ok=True)
        with open(args.json_path, "w", encoding="utf-8") as fh:
            json.dump(report, fh, ensure_ascii=False, indent=2)
        print(f"JSON report saved to: {args.json_path}")

    all_passed = report["total_tests"] > 0 and report["total_passed"] == report["total_tests"]
    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
