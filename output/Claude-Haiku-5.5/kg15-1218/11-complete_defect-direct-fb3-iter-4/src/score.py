"""Local scoring script.

Discovers unit tests in the ``tests/`` directory, runs each test case
independently, computes per-module pass rates and an overall total score,
prints a detailed report and optionally writes it to a JSON file.

Usage:
    python -m src.score [--user-id ID] [--name NAME] [--output report.json]
"""

import argparse
import datetime
import json
import os
import sys
import unittest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")


def _ensure_import_path():
    if PROJECT_ROOT not in sys.path:
        sys.path.insert(0, PROJECT_ROOT)


def discover_tests(tests_dir=TESTS_DIR):
    """Discover test modules matching ``test*.py`` under ``tests_dir``."""
    _ensure_import_path()
    loader = unittest.TestLoader()
    return loader.discover(start_dir=tests_dir, pattern="test*.py", top_level_dir=tests_dir)


def _iter_cases(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _iter_cases(item)
        else:
            yield item


def _module_name(case):
    """Return the module name a test case belongs to, derived from its id."""
    return case.id().rsplit(".", 2)[0]


def collect_results(tests_dir=TESTS_DIR):
    """Run every test case individually and return a list of (module, passed, test_id)."""
    results = []
    for case in _iter_cases(discover_tests(tests_dir)):
        result = unittest.TestResult()
        case.run(result)
        passed = result.wasSuccessful() and not result.skipped
        results.append((_module_name(case), passed, case.id()))
    return results


def compute_report(results, user_id=None, name=None):
    """Build a report dictionary from collected results."""
    modules = {}
    for module, passed, _ in results:
        stats = modules.setdefault(module, {"total": 0, "passed": 0})
        stats["total"] += 1
        if passed:
            stats["passed"] += 1

    module_report = {}
    for module, stats in sorted(modules.items()):
        rate = stats["passed"] / stats["total"] if stats["total"] else 0.0
        module_report[module] = {
            "total": stats["total"],
            "passed": stats["passed"],
            "pass_rate": round(rate * 100, 2),
            "score": round(rate * 100, 2),
        }

    total = sum(s["total"] for s in modules.values())
    passed = sum(s["passed"] for s in modules.values())
    total_score = round((passed / total) * 100, 2) if total else 0.0

    return {
        "identity": {"user_id": user_id, "name": name},
        "generated_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "modules": module_report,
        "total": {"total": total, "passed": passed, "score": total_score},
    }


def format_report(report):
    """Return a human-readable text representation of the report."""
    lines = []
    identity = report["identity"]
    lines.append("=" * 60)
    lines.append("Local Score Report")
    lines.append(f"User ID : {identity['user_id'] or '-'}")
    lines.append(f"Name    : {identity['name'] or '-'}")
    lines.append(f"Time    : {report['generated_at']}")
    lines.append("=" * 60)
    lines.append(f"{'Module':<40}{'Passed':>8}{'Total':>8}{'Score':>10}")
    lines.append("-" * 66)
    for module, stats in report["modules"].items():
        lines.append(
            f"{module:<40}{stats['passed']:>8}{stats['total']:>8}{stats['score']:>9.2f}%"
        )
    lines.append("-" * 66)
    total = report["total"]
    lines.append(f"{'TOTAL':<40}{total['passed']:>8}{total['total']:>8}{total['score']:>9.2f}%")
    lines.append("=" * 60)
    return "\n".join(lines)


def evaluate(user_id=None, name=None, output=None, tests_dir=TESTS_DIR):
    """Run scoring, print the report, optionally save JSON. Returns exit code."""
    results = collect_results(tests_dir)
    report = compute_report(results, user_id=user_id, name=name)
    print(format_report(report))
    if output:
        with open(output, "w", encoding="utf-8") as fh:
            json.dump(report, fh, ensure_ascii=False, indent=2)
        print(f"Report written to {output}")
    return 0 if report["total"]["total"] > 0 and report["total"]["passed"] == report["total"]["total"] else 1


def build_parser():
    parser = argparse.ArgumentParser(description="Run tests and compute local score.")
    parser.add_argument("--user-id", "--employee-id", dest="user_id", default=None,
                        help="Employee ID or user identifier")
    parser.add_argument("--name", default=None, help="User name")
    parser.add_argument("--output", default=None, help="Path of JSON report to write")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    return evaluate(user_id=args.user_id, name=args.name, output=args.output)


if __name__ == "__main__":
    raise SystemExit(main())
