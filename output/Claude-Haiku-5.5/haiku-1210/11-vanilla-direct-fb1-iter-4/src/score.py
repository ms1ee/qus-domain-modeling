"""Local scoring script.

Runs the unit tests located in the project's tests/ directory, groups the
results by functional module, and produces per-module pass rates and a total
score. Results can be written to a JSON report that records the submitter's
identity.
"""

import json
import os
import sys
import time
import unittest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(PROJECT_ROOT, "src")
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")
DEFAULT_REPORT = os.path.join(PROJECT_ROOT, "score_report.json")


class _ScoringResult(unittest.TestResult):
    """TestResult that tallies outcomes per functional module."""

    def __init__(self):
        super().__init__()
        self.module_total = {}
        self.module_failed = {}
        self.failed_ids = set()

    @staticmethod
    def module_of(test):
        name = test.id().split(".")[0]
        if name.startswith("test_"):
            name = name[len("test_"):]
        return name

    def _count(self, test):
        mod = self.module_of(test)
        self.module_total[mod] = self.module_total.get(mod, 0) + 1
        return mod

    def _fail(self, test):
        mod = self._count(test)
        self.module_failed[mod] = self.module_failed.get(mod, 0) + 1
        self.failed_ids.add(test.id())

    def addSuccess(self, test):
        super().addSuccess(test)
        self._count(test)

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self._fail(test)

    def addError(self, test, err):
        super().addError(test, err)
        self._fail(test)

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self._count(test)
        mod = self.module_of(test)
        self.module_failed[mod] = self.module_failed.get(mod, 0) + 1
        self.failed_ids.add(test.id())


def run_scoring(user_id=None, name=None, report_path=DEFAULT_REPORT, verbose=True):
    """Run tests, compute module scores and total score.

    Returns a dict containing identity, per-module details and the total score.
    """
    if SRC_DIR not in sys.path:
        sys.path.insert(0, SRC_DIR)

    result = _ScoringResult()
    if os.path.isdir(TESTS_DIR):
        loader = unittest.TestLoader()
        suite = loader.discover(start_dir=TESTS_DIR, top_level_dir=TESTS_DIR)
        suite.run(result)

    modules = {}
    for mod in sorted(result.module_total):
        total = result.module_total[mod]
        failed = result.module_failed.get(mod, 0)
        passed = total - failed
        rate = (passed / total * 100.0) if total else 0.0
        modules[mod] = {
            "total": total,
            "passed": passed,
            "failed": failed,
            "pass_rate": round(rate, 2),
        }

    if modules:
        total_score = round(
            sum(m["pass_rate"] for m in modules.values()) / len(modules), 2
        )
    else:
        total_score = 0.0

    report = {
        "user_id": user_id,
        "name": name,
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "tests_run": result.testsRun,
        "modules": modules,
        "failed_tests": sorted(result.failed_ids),
        "total_score": total_score,
    }

    if verbose:
        _print_report(report)

    if report_path:
        with open(report_path, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2, ensure_ascii=False)
        if verbose:
            print(f"Report written to: {report_path}")

    return report


def _print_report(report):
    print("=" * 60)
    print("Local Score Report")
    print("=" * 60)
    if report["user_id"] or report["name"]:
        print(f"User ID : {report['user_id'] or '-'}")
        print(f"Name    : {report['name'] or '-'}")
    print(f"Time    : {report['timestamp']}")
    print("-" * 60)
    print(f"{'Module':<20}{'Total':>8}{'Passed':>8}{'Failed':>8}{'Rate(%)':>12}")
    for mod, info in report["modules"].items():
        print(
            f"{mod:<20}{info['total']:>8}{info['passed']:>8}"
            f"{info['failed']:>8}{info['pass_rate']:>12.2f}"
        )
    if not report["modules"]:
        print("No tests found.")
    print("-" * 60)
    print(f"Total score: {report['total_score']:.2f} / 100")
    if report["failed_tests"]:
        print("Failed tests:")
        for tid in report["failed_tests"]:
            print(f"  - {tid}")
    print("=" * 60)


if __name__ == "__main__":
    report = run_scoring()
    sys.exit(0 if report["total_score"] == 100.0 else 1)
