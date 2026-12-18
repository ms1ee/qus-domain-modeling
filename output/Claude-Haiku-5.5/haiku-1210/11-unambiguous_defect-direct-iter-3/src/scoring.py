"""Local scoring: runs the unit tests in tests/ and computes per-module pass rates."""

import json
import sys
import unittest
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
PROJECT_DIR = SRC_DIR.parent
DEFAULT_TESTS_DIR = PROJECT_DIR / "tests"


def _iter_cases(suite):
    """Flatten nested test suites into individual test cases."""
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _iter_cases(item)
        else:
            yield item


def _module_name(case):
    """Map a test case to a module name, e.g. tests.test_comparator -> comparator."""
    module = type(case).__module__ or ""
    short = module.rsplit(".", 1)[-1]
    if short.startswith("test_"):
        short = short[len("test_"):]
    return short or "unknown"


def _percent(passed, total):
    if total == 0:
        return 0.0
    return round(passed * 100.0 / total, 2)


def run_scoring(tests_dir=None):
    """Discover and run all tests, returning a report dictionary.

    Report structure:
        {
            "modules": {name: {"total": int, "passed": int, "failed": int, "score": float}},
            "total_tests": int,
            "total_passed": int,
            "total_failed": int,
            "total_score": float,
        }
    """
    tests_dir = Path(tests_dir) if tests_dir is not None else DEFAULT_TESTS_DIR
    if str(SRC_DIR) not in sys.path:
        sys.path.insert(0, str(SRC_DIR))

    modules = {}
    if tests_dir.is_dir():
        loader = unittest.TestLoader()
        suite = loader.discover(start_dir=str(tests_dir), pattern="test_*.py")
        for case in _iter_cases(suite):
            name = _module_name(case)
            entry = modules.setdefault(name, {"total": 0, "passed": 0, "failed": 0, "score": 0.0})
            result = unittest.TestResult()
            case.run(result)
            ok = not (result.failures or result.errors or result.skipped or result.unexpectedSuccesses)
            entry["total"] += 1
            if ok:
                entry["passed"] += 1
            else:
                entry["failed"] += 1

    for entry in modules.values():
        entry["score"] = _percent(entry["passed"], entry["total"])

    total_tests = sum(e["total"] for e in modules.values())
    total_passed = sum(e["passed"] for e in modules.values())
    total_failed = total_tests - total_passed
    return {
        "modules": dict(sorted(modules.items())),
        "total_tests": total_tests,
        "total_passed": total_passed,
        "total_failed": total_failed,
        "total_score": _percent(total_passed, total_tests),
    }


def format_report(report, user_id=None, name=None):
    """Render a report dictionary as human-readable text."""
    lines = []
    lines.append("=" * 60)
    lines.append("Score Report")
    if user_id:
        lines.append(f"User ID : {user_id}")
    if name:
        lines.append(f"Name    : {name}")
    lines.append("=" * 60)
    lines.append(f"{'Module':<20}{'Passed':>10}{'Total':>10}{'Score':>12}")
    lines.append("-" * 60)
    for module, entry in report["modules"].items():
        lines.append(
            f"{module:<20}{entry['passed']:>10}{entry['total']:>10}{entry['score']:>11.2f}%"
        )
    if not report["modules"]:
        lines.append("No tests were discovered.")
    lines.append("-" * 60)
    lines.append(
        f"{'TOTAL':<20}{report['total_passed']:>10}{report['total_tests']:>10}"
        f"{report['total_score']:>11.2f}%"
    )
    lines.append("=" * 60)
    return "\n".join(lines)


def save_report(report, path, user_id=None, name=None):
    """Write the report as JSON, including identity information."""
    payload = {"user_id": user_id, "name": name, **report}
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)


if __name__ == "__main__":
    print(format_report(run_scoring()))
