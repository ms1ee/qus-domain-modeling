"""Local scoring: runs the unit tests under tests/ and computes module pass rates."""

import json
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SRC_DIR.parent
DEFAULT_TESTS_DIR = PROJECT_ROOT / "tests"
TEST_PATTERN = "test_*.py"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


def _iter_cases(suite):
    """Yield every individual test case from a (possibly nested) suite."""
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _iter_cases(item)
        else:
            yield item


def _module_key(test_id):
    """Derive a display module name from a test id such as 'test_compare.TestX.test_y'."""
    module = test_id.split(".", 1)[0]
    if module.startswith("test_"):
        module = module[len("test_"):]
    return module


def collect_module_stats(tests_dir=DEFAULT_TESTS_DIR):
    """Run all tests and return per-module counters.

    Returns a dict: module name -> {"total": int, "passed": int, "failed": int}.
    """
    tests_dir = Path(tests_dir)
    if not tests_dir.is_dir():
        raise FileNotFoundError(f"tests directory not found: {tests_dir}")

    loader = unittest.TestLoader()
    suite = loader.discover(
        start_dir=str(tests_dir),
        pattern=TEST_PATTERN,
        top_level_dir=str(tests_dir),
    )

    modules = {}
    for case in _iter_cases(suite):
        key = _module_key(case.id())
        stats = modules.setdefault(key, {"total": 0, "passed": 0, "failed": 0})
        result = unittest.TestResult()
        case.run(result)
        ok = result.wasSuccessful() and not result.skipped
        stats["total"] += 1
        if ok:
            stats["passed"] += 1
        else:
            stats["failed"] += 1
    return modules


def compute_scores(modules):
    """Compute per-module scores (0-100) and the total score.

    Total score is the mean of module scores, rounded to two decimals.
    """
    report_modules = {}
    for name in sorted(modules):
        stats = modules[name]
        score = round(stats["passed"] / stats["total"] * 100, 2) if stats["total"] else 0.0
        report_modules[name] = {
            "total": stats["total"],
            "passed": stats["passed"],
            "failed": stats["failed"],
            "score": score,
        }
    total_tests = sum(m["total"] for m in report_modules.values())
    total_passed = sum(m["passed"] for m in report_modules.values())
    if report_modules:
        total_score = round(
            sum(m["score"] for m in report_modules.values()) / len(report_modules), 2
        )
    else:
        total_score = 0.0
    return {
        "modules": report_modules,
        "total_tests": total_tests,
        "total_passed": total_passed,
        "total_score": total_score,
    }


def build_report(identity, tests_dir=DEFAULT_TESTS_DIR):
    """Build a full scoring report including submitter identity."""
    modules = collect_module_stats(tests_dir)
    report = compute_scores(modules)
    report["identity"] = {
        "employee_id": identity.get("employee_id"),
        "name": identity.get("name"),
    }
    report["generated_at"] = datetime.now(timezone.utc).isoformat()
    return report


def format_report(report):
    """Return a human-readable text report."""
    identity = report.get("identity", {})
    lines = [
        "=" * 60,
        "Local Score Report",
        "=" * 60,
        f"Name        : {identity.get('name') or 'anonymous'}",
        f"Employee ID : {identity.get('employee_id') or 'N/A'}",
        f"Generated   : {report.get('generated_at', '')}",
        "-" * 60,
        f"{'Module':<28}{'Total':>7}{'Passed':>8}{'Failed':>8}{'Score':>9}",
        "-" * 60,
    ]
    for name, m in report["modules"].items():
        lines.append(
            f"{name:<28}{m['total']:>7}{m['passed']:>8}{m['failed']:>8}{m['score']:>9.2f}"
        )
    if not report["modules"]:
        lines.append("No tests found.")
    lines.extend([
        "-" * 60,
        f"Total tests : {report['total_tests']}",
        f"Total passed: {report['total_passed']}",
        f"TOTAL SCORE : {report['total_score']:.2f} / 100",
        "=" * 60,
    ])
    return "\n".join(lines)


def write_json(report, output_path):
    """Write the report as JSON to output_path, creating parent directories."""
    path = Path(output_path)
    if path.parent and not path.parent.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2, ensure_ascii=False)
    return path
