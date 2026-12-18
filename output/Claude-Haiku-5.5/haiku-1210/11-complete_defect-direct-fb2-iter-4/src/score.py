"""Local scoring script.

Runs the unit tests in the ``tests/`` directory, computes the pass rate of
each test module and an overall score, and prints a detailed report.
"""

import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC_DIR = HERE
TESTS_DIR = os.path.join(ROOT, "tests")

if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)


def _iter_cases(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _iter_cases(item)
        else:
            yield item


def _module_label(case):
    module = type(case).__module__
    if module.startswith("unittest"):
        return "import_errors"
    return module


def evaluate(tests_dir=TESTS_DIR):
    """Run the tests and return a dictionary with the scoring results."""
    if not os.path.isdir(tests_dir):
        suite = unittest.TestSuite()
    else:
        loader = unittest.TestLoader()
        suite = loader.discover(
            start_dir=tests_dir, pattern="test_*.py", top_level_dir=tests_dir
        )

    cases = list(_iter_cases(suite))
    result = unittest.TestResult()
    suite.run(result)

    failed_ids = set()
    for case, _ in list(result.failures) + list(result.errors):
        failed_ids.add(case.id())

    modules = {}
    for case in cases:
        label = _module_label(case)
        stats = modules.setdefault(label, {"total": 0, "passed": 0})
        stats["total"] += 1
        if case.id() not in failed_ids:
            stats["passed"] += 1

    for stats in modules.values():
        stats["pass_rate"] = (
            round(stats["passed"] / stats["total"] * 100, 2) if stats["total"] else 0.0
        )

    total = sum(s["total"] for s in modules.values())
    passed = sum(s["passed"] for s in modules.values())
    score = round(passed / total * 100, 2) if total else 0.0

    return {
        "modules": modules,
        "total": total,
        "passed": passed,
        "failed": total - passed,
        "score": score,
        "all_passed": total > 0 and passed == total and result.wasSuccessful(),
    }


def format_report(report, user_id=None, name=None):
    lines = []
    lines.append("=" * 60)
    lines.append("Local Score Report")
    if user_id:
        lines.append(f"Employee ID : {user_id}")
    if name:
        lines.append(f"Name        : {name}")
    lines.append("-" * 60)
    if not report["modules"]:
        lines.append("No tests found.")
    for label in sorted(report["modules"]):
        s = report["modules"][label]
        lines.append(
            f"{label:<40} {s['passed']:>3}/{s['total']:<3} "
            f"pass rate {s['pass_rate']:6.2f}%"
        )
    lines.append("-" * 60)
    lines.append(
        f"Tests passed: {report['passed']}/{report['total']}   "
        f"Total score: {report['score']:.2f}/100"
    )
    lines.append("=" * 60)
    return "\n".join(lines)


def main(argv=None):
    import argparse

    parser = argparse.ArgumentParser(description="Run tests and compute local score.")
    parser.add_argument("--id", dest="user_id", default=None, help="Employee ID")
    parser.add_argument("--name", default=None, help="User name")
    parser.add_argument("--report", default=None, help="Optional JSON report output path")
    args = parser.parse_args(argv)

    report = evaluate()
    print(format_report(report, args.user_id, args.name))

    if args.report:
        payload = dict(report)
        payload["user_id"] = args.user_id
        payload["name"] = args.name
        with open(args.report, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2, ensure_ascii=False)
        print(f"JSON report written to: {args.report}")

    return 0 if report["all_passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
