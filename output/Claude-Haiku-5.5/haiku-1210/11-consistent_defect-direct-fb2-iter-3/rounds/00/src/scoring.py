"""Local scoring script.

Discovers unit tests in the project's ``tests/`` directory, runs them grouped
by test module, computes per-module pass rates and a total score, and writes a
JSON report archived with the submitter's identity.
"""

import io
import json
import os
import sys
import time
import unittest
from collections import OrderedDict

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")
DEFAULT_REPORT_DIR = os.path.join(PROJECT_ROOT, "reports")

if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)


def _flatten(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _flatten(item)
        else:
            yield item


def collect_tests(tests_dir=TESTS_DIR):
    """Discover all test cases under ``tests_dir``."""
    if not os.path.isdir(tests_dir):
        return unittest.TestSuite()
    loader = unittest.TestLoader()
    return loader.discover(
        start_dir=tests_dir, pattern="test_*.py", top_level_dir=tests_dir
    )


def group_by_module(suite):
    """Group test cases by their defining test module name."""
    groups = OrderedDict()
    for case in _flatten(suite):
        module = type(case).__module__
        groups.setdefault(module, []).append(case)
    return groups


def _display_name(module):
    return module[len("test_"):] if module.startswith("test_") else module


def run_module(module, cases):
    """Run the cases of one module and return its statistics."""
    stream = io.StringIO()
    runner = unittest.TextTestRunner(stream=stream, verbosity=0)
    result = runner.run(unittest.TestSuite(cases))
    total = result.testsRun
    failed = len(result.failures) + len(result.errors)
    passed = total - failed
    pass_rate = (passed / total) if total else 0.0
    return OrderedDict(
        [
            ("module", _display_name(module)),
            ("total", total),
            ("passed", passed),
            ("failed", failed),
            ("pass_rate", round(pass_rate, 4)),
            ("score", round(pass_rate * 100, 2)),
        ]
    )


def evaluate(tests_dir=TESTS_DIR):
    """Run all tests and return a list of per-module statistics."""
    suite = collect_tests(tests_dir)
    return [run_module(module, cases) for module, cases in group_by_module(suite).items()]


def compute_total_score(module_stats):
    """Total score: average of module scores (each module weighted equally)."""
    if not module_stats:
        return 0.0
    return round(sum(m["score"] for m in module_stats) / len(module_stats), 2)


def build_report(module_stats, employee_id=None, name=None):
    return OrderedDict(
        [
            ("employee_id", employee_id),
            ("name", name),
            ("timestamp", time.strftime("%Y-%m-%d %H:%M:%S")),
            ("modules", module_stats),
            ("total_tests", sum(m["total"] for m in module_stats)),
            ("total_passed", sum(m["passed"] for m in module_stats)),
            ("total_score", compute_total_score(module_stats)),
        ]
    )


def write_report(report, report_dir=DEFAULT_REPORT_DIR):
    """Write the report as JSON, named after the identity and timestamp."""
    os.makedirs(report_dir, exist_ok=True)
    ident = report.get("employee_id") or "anonymous"
    safe_ident = "".join(c if c.isalnum() or c in "-_" else "_" for c in str(ident))
    stamp = time.strftime("%Y%m%d_%H%M%S")
    path = os.path.join(report_dir, f"report_{safe_ident}_{stamp}.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2, ensure_ascii=False)
    return path


def print_report(report, out=None):
    out = out or sys.stdout
    out.write("=" * 64 + "\n")
    out.write("Local Score Report\n")
    out.write(f"Employee ID : {report['employee_id'] or '-'}\n")
    out.write(f"Name        : {report['name'] or '-'}\n")
    out.write(f"Timestamp   : {report['timestamp']}\n")
    out.write("-" * 64 + "\n")
    out.write(f"{'Module':<20}{'Total':>8}{'Passed':>8}{'Failed':>8}{'Pass%':>10}{'Score':>10}\n")
    for m in report["modules"]:
        out.write(
            f"{m['module']:<20}{m['total']:>8}{m['passed']:>8}{m['failed']:>8}"
            f"{m['pass_rate'] * 100:>9.2f}%{m['score']:>10.2f}\n"
        )
    out.write("-" * 64 + "\n")
    out.write(
        f"Total tests: {report['total_tests']}, passed: {report['total_passed']}\n"
    )
    out.write(f"TOTAL SCORE: {report['total_score']:.2f} / 100\n")
    out.write("=" * 64 + "\n")


def run_scoring(employee_id=None, name=None, report_dir=DEFAULT_REPORT_DIR,
                tests_dir=TESTS_DIR, verbose=True):
    """Run tests, print the score, archive the report, and return it."""
    stats = evaluate(tests_dir)
    report = build_report(stats, employee_id=employee_id, name=name)
    if verbose:
        print_report(report)
    path = write_report(report, report_dir)
    if verbose:
        print(f"Report saved to: {path}")
    return report


if __name__ == "__main__":
    run_scoring()
