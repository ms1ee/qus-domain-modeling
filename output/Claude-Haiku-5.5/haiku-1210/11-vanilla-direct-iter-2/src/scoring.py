"""Local scoring script.

Discovers test modules under tests/ (files named test_*.py), runs them,
and reports per-module pass rates and an overall total score.
"""

import datetime
import json
import os
import sys
import unittest

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")


def _ensure_import_paths():
    for path in (PROJECT_ROOT, os.path.join(PROJECT_ROOT, "src")):
        if path not in sys.path:
            sys.path.insert(0, path)


def discover_test_modules(tests_dir=TESTS_DIR):
    """Return the sorted list of test module file names (without .py) in tests_dir."""
    if not os.path.isdir(tests_dir):
        return []
    files = sorted(
        name for name in os.listdir(tests_dir)
        if name.startswith("test_") and name.endswith(".py")
    )
    return [name[:-3] for name in files]


def run_module_tests(module_name, tests_dir=TESTS_DIR):
    """Run one test module and return its statistics as a dict."""
    loader = unittest.TestLoader()
    try:
        suite = loader.discover(
            start_dir=tests_dir,
            pattern=module_name + ".py",
            top_level_dir=tests_dir,
        )
    except Exception as exc:  # pragma: no cover - defensive
        return {"module": module_name, "total": 1, "passed": 0,
                "failed": 1, "score": 0.0, "error": str(exc)}

    result = unittest.TestResult()
    suite.run(result)
    total = result.testsRun
    failed = len(result.failures) + len(result.errors)
    passed = max(total - failed, 0)
    score = round(passed * 100.0 / total, 2) if total else 0.0
    return {
        "module": module_name,
        "total": total,
        "passed": passed,
        "failed": failed,
        "score": score,
    }


def compute_scores(tests_dir=TESTS_DIR):
    """Run all test modules and compute the overall score."""
    _ensure_import_paths()
    modules = [run_module_tests(name, tests_dir)
               for name in discover_test_modules(tests_dir)]
    total = sum(m["total"] for m in modules)
    passed = sum(m["passed"] for m in modules)
    total_score = round(passed * 100.0 / total, 2) if total else 0.0
    return {
        "generated_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "modules": modules,
        "total_tests": total,
        "passed_tests": passed,
        "total_score": total_score,
    }


def format_report(report, user_id=None, name=None):
    lines = []
    lines.append("=" * 60)
    lines.append("Local Score Report")
    lines.append("=" * 60)
    lines.append("Generated at : {}".format(report["generated_at"]))
    lines.append("User ID      : {}".format(user_id or "anonymous"))
    lines.append("Name         : {}".format(name or "anonymous"))
    lines.append("-" * 60)
    if not report["modules"]:
        lines.append("No test modules found.")
    for m in report["modules"]:
        lines.append("{:<28} passed {:>3}/{:<3} score {:>6.2f}".format(
            m["module"], m["passed"], m["total"], m["score"]))
    lines.append("-" * 60)
    lines.append("Total tests  : {}".format(report["total_tests"]))
    lines.append("Passed tests : {}".format(report["passed_tests"]))
    lines.append("TOTAL SCORE  : {:.2f} / 100".format(report["total_score"]))
    lines.append("=" * 60)
    return "\n".join(lines)


def save_report(report, output_path, user_id=None, name=None):
    """Archive the report as JSON, including the user identity."""
    data = dict(report)
    data["user_id"] = user_id or "anonymous"
    data["name"] = name or "anonymous"
    directory = os.path.dirname(os.path.abspath(output_path))
    os.makedirs(directory, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)


def run_scoring(user_id=None, name=None, output_path=None, tests_dir=TESTS_DIR):
    """Run tests, print the report, optionally archive it, and return the report."""
    report = compute_scores(tests_dir)
    print(format_report(report, user_id, name))
    if output_path:
        save_report(report, output_path, user_id, name)
        print("Report saved to: {}".format(output_path))
    return report


def main(argv=None):
    import argparse

    parser = argparse.ArgumentParser(description="Run tests and produce a local score.")
    parser.add_argument("--user-id", default=None, help="Employee ID or user identifier")
    parser.add_argument("--name", default=None, help="User display name")
    parser.add_argument("--output", default=None, help="Path to save the JSON report")
    parser.add_argument("--tests-dir", default=TESTS_DIR, help="Directory with test modules")
    args = parser.parse_args(argv)

    report = run_scoring(args.user_id, args.name, args.output, args.tests_dir)
    return 0 if report["total_score"] == 100.0 else 1


if __name__ == "__main__":
    _ensure_import_paths()
    sys.exit(main())
