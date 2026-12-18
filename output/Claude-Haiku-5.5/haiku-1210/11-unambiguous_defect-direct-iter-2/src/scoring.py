"""Local scoring: runs the unit tests in tests/ and computes per-module pass rates.

Each test module named test_<module>.py contributes one scored module.
Module score = passed / total * 100. Total score = mean of module scores.
"""

import datetime
import io
import json
import os
import sys
import unittest

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

_FAILED_TEST_PREFIX = "unittest.loader._FailedTest."


def _iter_cases(suite):
    """Yield every individual test case from a (possibly nested) suite."""
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _iter_cases(item)
        else:
            yield item


def _module_key(case):
    """Return the test module name (e.g. 'test_utils') that a test case belongs to."""
    case_id = case.id()
    if case_id.startswith(_FAILED_TEST_PREFIX):
        return case_id[len(_FAILED_TEST_PREFIX):]
    return case_id.split(".")[0]


def _module_label(key):
    """Convert 'test_utils' to 'utils'."""
    return key[len("test_"):] if key.startswith("test_") else key


def run_scoring(tests_dir, identity=None):
    """Run all tests in tests_dir and return a report dictionary."""
    if not os.path.isdir(tests_dir):
        raise FileNotFoundError(f"tests directory not found: {tests_dir}")

    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=tests_dir, pattern="test_*.py", top_level_dir=tests_dir)
    cases = list(_iter_cases(suite))

    runner = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0)
    result = runner.run(suite)

    failed_ids = {test.id() for test, _ in list(result.failures) + list(result.errors)}
    skipped_ids = {test.id() for test, _ in result.skipped}

    modules = {}
    for case in cases:
        key = _module_key(case)
        stats = modules.setdefault(key, {
            "total": 0,
            "passed": 0,
            "failed": 0,
            "skipped": 0,
            "failed_tests": [],
        })
        stats["total"] += 1
        case_id = case.id()
        if case_id in failed_ids:
            stats["failed"] += 1
            stats["failed_tests"].append(case_id)
        elif case_id in skipped_ids:
            stats["skipped"] += 1
        else:
            stats["passed"] += 1

    scored_modules = {}
    for key in sorted(modules):
        stats = modules[key]
        total = stats["total"]
        score = round(stats["passed"] / total * 100, 2) if total else 0.0
        scored_modules[_module_label(key)] = {
            "total": total,
            "passed": stats["passed"],
            "failed": stats["failed"],
            "skipped": stats["skipped"],
            "pass_rate": score,
            "failed_tests": stats["failed_tests"],
        }

    if scored_modules:
        total_score = round(
            sum(m["pass_rate"] for m in scored_modules.values()) / len(scored_modules), 2
        )
    else:
        total_score = 0.0

    return {
        "identity": dict(identity or {}),
        "generated_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "modules": scored_modules,
        "total_score": total_score,
        "summary": {
            "tests_run": result.testsRun,
            "failures": len(result.failures),
            "errors": len(result.errors),
            "skipped": len(result.skipped),
        },
    }


def format_report(report):
    """Return a human-readable text version of a scoring report."""
    lines = []
    identity = report.get("identity", {})
    if identity:
        lines.append("Identity: " + ", ".join(f"{k}={v}" for k, v in identity.items()))
    lines.append(f"Generated at: {report.get('generated_at', '')}")
    lines.append("")
    lines.append(f"{'Module':<20}{'Total':>8}{'Passed':>8}{'Failed':>8}{'Skipped':>9}{'Score':>10}")
    lines.append("-" * 63)
    for name, m in report.get("modules", {}).items():
        lines.append(
            f"{name:<20}{m['total']:>8}{m['passed']:>8}{m['failed']:>8}"
            f"{m['skipped']:>9}{m['pass_rate']:>9.2f}%"
        )
        for failed in m.get("failed_tests", []):
            lines.append(f"    FAILED: {failed}")
    lines.append("-" * 63)
    lines.append(f"Total score: {report.get('total_score', 0.0):.2f} / 100")
    return "\n".join(lines)


def save_report(report, path):
    """Write the report as JSON to path, creating parent directories if needed."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2, ensure_ascii=False)
