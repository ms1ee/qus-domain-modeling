"""Local scoring: runs the unit tests in tests/ grouped by module and
computes per-module pass rates and an overall score."""

import io
import platform
import sys
import datetime as dt
import unittest
from collections import OrderedDict


def _iter_cases(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _iter_cases(item)
        else:
            yield item


def _module_key(case) -> str:
    # Discovery import errors are represented by unittest's _FailedTest,
    # whose method name holds the failing module name.
    if type(case).__name__ == "_FailedTest":
        return str(getattr(case, "_testMethodName", "import_error"))
    return type(case).__module__


def evaluate(tests_dir: str) -> dict:
    """Discover and run all tests under *tests_dir*, grouped by module.

    Returns a report dict with per-module statistics, a total score
    (average of module pass-rate scores, 0-100), and metadata.
    """
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=tests_dir, pattern="test*.py",
                            top_level_dir=tests_dir)

    groups = OrderedDict()
    for case in _iter_cases(suite):
        groups.setdefault(_module_key(case), []).append(case)

    modules = OrderedDict()
    for name in sorted(groups):
        stream = io.StringIO()
        runner = unittest.TextTestRunner(stream=stream, verbosity=0)
        result = runner.run(unittest.TestSuite(groups[name]))

        total = result.testsRun
        failures = list(result.failures) + list(result.errors)
        failed = len(failures)
        skipped = len(result.skipped)
        passed = max(total - failed - skipped, 0)
        rate = (passed / total) if total else 0.0
        modules[name] = {
            "total": total,
            "passed": passed,
            "failed": failed,
            "skipped": skipped,
            "score": round(rate * 100, 2),
            "failed_tests": [test.id() for test, _ in failures],
        }

    if modules:
        total_score = round(
            sum(m["score"] for m in modules.values()) / len(modules), 2)
    else:
        total_score = 0.0

    all_passed = bool(modules) and all(
        m["failed"] == 0 and m["skipped"] == 0 for m in modules.values())

    return {
        "generated_at": dt.datetime.now().isoformat(timespec="seconds"),
        "python_version": platform.python_version(),
        "modules": modules,
        "total_score": total_score,
        "all_passed": all_passed,
    }


def print_report(report: dict, identity: dict | None = None, out=None) -> None:
    """Print a human-readable score table to *out* (default stdout)."""
    out = out or sys.stdout
    if identity:
        out.write("Submitted by: " + ", ".join(
            f"{k}={v}" for k, v in identity.items() if v) + "\n")
    out.write(f"Generated at: {report['generated_at']}\n")
    out.write("-" * 72 + "\n")
    out.write(f"{'Module':<28}{'Total':>8}{'Passed':>8}{'Failed':>8}"
              f"{'Skipped':>9}{'Score':>9}\n")
    out.write("-" * 72 + "\n")
    for name, m in report["modules"].items():
        out.write(f"{name:<28}{m['total']:>8}{m['passed']:>8}{m['failed']:>8}"
                  f"{m['skipped']:>9}{m['score']:>8.2f}%\n")
    out.write("-" * 72 + "\n")
    out.write(f"{'TOTAL SCORE':<63}{report['total_score']:>8.2f}\n")

    failed = [t for m in report["modules"].values() for t in m["failed_tests"]]
    if failed:
        out.write("\nFailed tests:\n")
        for test_id in failed:
            out.write(f"  - {test_id}\n")
