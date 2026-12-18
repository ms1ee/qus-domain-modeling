"""Local test execution and scoring.

Discovers the unit tests in the tests/ directory, groups results by functional
module (test_<module>.py -> <module>), and computes pass rates and scores.
"""

import datetime
import unittest

TEST_PREFIX = "test_"


def _flatten(suite):
    """Yield every individual test case contained in a (possibly nested) suite."""
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _flatten(item)
        else:
            yield item


def _module_name(test):
    """Derive the functional module name from a test case's module name."""
    module = type(test).__module__
    if module.startswith(TEST_PREFIX):
        module = module[len(TEST_PREFIX):]
    return module


def discover_tests(tests_dir):
    """Discover test_*.py files in tests_dir and return a unittest suite."""
    loader = unittest.TestLoader()
    return loader.discover(start_dir=tests_dir, pattern="test_*.py", top_level_dir=tests_dir)


def run_tests(tests_dir):
    """Run all discovered tests and collect per-module statistics.

    Returns a tuple (modules, failures):
      modules  -- dict: module name -> {"total", "passed", "failed", "pass_rate"}
      failures -- list of human-readable failure descriptions
    """
    suite = discover_tests(tests_dir)
    modules = {}
    failures = []
    for case in _flatten(suite):
        name = _module_name(case)
        stats = modules.setdefault(name, {"total": 0, "passed": 0, "failed": 0})
        result = unittest.TestResult()
        case.run(result)
        stats["total"] += 1
        bad = result.failures + result.errors
        if bad:
            stats["failed"] += 1
            for test, traceback_text in bad:
                failures.append(f"[{name}] {test.id()}\n{traceback_text.rstrip()}")
        else:
            stats["passed"] += 1

    for stats in modules.values():
        stats["pass_rate"] = _percent(stats["passed"], stats["total"])
    return modules, failures


def _percent(passed, total):
    """Return passed/total as a percentage rounded to two decimals (0.0 when total is 0)."""
    if total == 0:
        return 0.0
    return round(passed * 100.0 / total, 2)


def build_report(modules, failures, user_id, user_name):
    """Build a report dictionary with module scores and the total score."""
    total = sum(stats["total"] for stats in modules.values())
    passed = sum(stats["passed"] for stats in modules.values())
    failed = sum(stats["failed"] for stats in modules.values())
    return {
        "user_id": user_id,
        "user_name": user_name,
        "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
        "modules": {name: dict(modules[name]) for name in sorted(modules)},
        "total_tests": total,
        "passed_tests": passed,
        "failed_tests": failed,
        "total_score": _percent(passed, total),
        "failures": list(failures),
    }


def format_report(report):
    """Render a report dictionary as a human-readable text block."""
    lines = []
    lines.append("=" * 60)
    lines.append("Local Score Report")
    lines.append("=" * 60)
    lines.append(f"User ID   : {report['user_id']}")
    lines.append(f"User Name : {report['user_name']}")
    lines.append(f"Timestamp : {report['timestamp']}")
    lines.append("-" * 60)
    lines.append(f"{'Module':<24}{'Total':>8}{'Passed':>8}{'Failed':>8}{'Score':>10}")
    for name, stats in report["modules"].items():
        lines.append(
            f"{name:<24}{stats['total']:>8}{stats['passed']:>8}"
            f"{stats['failed']:>8}{stats['pass_rate']:>9.2f}%"
        )
    lines.append("-" * 60)
    lines.append(
        f"{'TOTAL':<24}{report['total_tests']:>8}{report['passed_tests']:>8}"
        f"{report['failed_tests']:>8}{report['total_score']:>9.2f}%"
    )
    lines.append("=" * 60)
    lines.append(f"Total Score: {report['total_score']:.2f} / 100")
    if report["failures"]:
        lines.append("-" * 60)
        lines.append("Failure details:")
        for failure in report["failures"]:
            lines.append(failure)
            lines.append("")
    return "\n".join(lines)
