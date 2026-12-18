"""Local scoring script.

Runs all unit tests under tests/, computes pass rates per test module,
prints a detailed score report and an overall total score, and optionally
archives the report as JSON for team self-check and quality control.
"""

import datetime
import json
import os
import re
import sys
import unittest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(PROJECT_ROOT, "src")
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")


def _ensure_paths() -> None:
    """Make sure src/ and tests/ are importable."""
    for path in (SRC_DIR, TESTS_DIR):
        if path not in sys.path:
            sys.path.insert(0, path)


def _iter_cases(suite):
    """Flatten a (possibly nested) unittest suite into individual test cases."""
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _iter_cases(item)
        else:
            yield item


def _module_of(case) -> str:
    """Determine the test module name a test case belongs to."""
    parts = case.id().split(".")
    if parts and parts[0] == "unittest" and len(parts) > 1:
        # Discovery import failures are reported under unittest.loader.
        return parts[-1]
    return parts[0] if parts else "unknown"


def _module_label(module_name: str) -> str:
    """Convert a module name like test_utils into a readable label."""
    name = module_name[len("test_"):] if module_name.startswith("test_") else module_name
    return name.replace("_", " ").title()


def collect_and_run(tests_dir: str = TESTS_DIR) -> dict:
    """Discover and run every test case, grouped by test module.

    Returns a dict with per-module details and overall totals.
    """
    modules = {}
    total = 0
    passed_total = 0

    if not os.path.isdir(tests_dir):
        return {
            "modules": {},
            "total_tests": 0,
            "passed_tests": 0,
            "total_score": 0.0,
            "note": f"tests directory not found: {tests_dir}",
        }

    _ensure_paths()
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=tests_dir, pattern="test_*.py",
                            top_level_dir=tests_dir)

    for case in _iter_cases(suite):
        module = _module_of(case)
        entry = modules.setdefault(module, {
            "label": _module_label(module),
            "total": 0,
            "passed": 0,
            "failed_tests": [],
        })
        result = unittest.TestResult()
        case.run(result)
        ok = not result.failures and not result.errors and not result.skipped

        entry["total"] += 1
        total += 1
        if ok:
            entry["passed"] += 1
            passed_total += 1
        else:
            entry["failed_tests"].append(case.id())

    for entry in modules.values():
        entry["pass_rate"] = round(entry["passed"] / entry["total"] * 100, 2) \
            if entry["total"] else 0.0

    total_score = round(passed_total / total * 100, 2) if total else 0.0
    return {
        "modules": modules,
        "total_tests": total,
        "passed_tests": passed_total,
        "total_score": total_score,
    }


def _print_report(user_id: str, user_name: str, report: dict) -> None:
    print("=" * 60)
    print("Local Score Report")
    print(f"User ID  : {user_id}")
    print(f"User Name: {user_name}")
    print(f"Time     : {datetime.datetime.now().isoformat(timespec='seconds')}")
    print("=" * 60)
    if report.get("note"):
        print(report["note"])
    header = f"{'Module':<30}{'Passed':>8}{'Total':>8}{'Pass Rate':>12}"
    print(header)
    print("-" * len(header))
    for name, entry in sorted(report["modules"].items()):
        print(f"{entry['label']:<30}{entry['passed']:>8}{entry['total']:>8}"
              f"{entry['pass_rate']:>11.2f}%")
        for failed in entry["failed_tests"]:
            print(f"    FAILED: {failed}")
    print("-" * len(header))
    print(f"Total: {report['passed_tests']}/{report['total_tests']} tests passed")
    print(f"TOTAL SCORE: {report['total_score']:.2f} / 100")
    print("=" * 60)


def _safe_name(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]+", "_", text) or "anonymous"


def run_scoring(user_id: str = "anonymous", user_name: str = "anonymous",
                output_dir: str = None, tests_dir: str = TESTS_DIR) -> dict:
    """Run tests, print the score report and optionally archive it as JSON.

    Returns the report dictionary, extended with identity and timestamp.
    """
    report = collect_and_run(tests_dir)
    report["user_id"] = user_id
    report["user_name"] = user_name
    report["timestamp"] = datetime.datetime.now().isoformat(timespec="seconds")

    _print_report(user_id, user_name, report)

    if output_dir:
        os.makedirs(output_dir, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"report_{_safe_name(user_id)}_{_safe_name(user_name)}_{stamp}.json"
        path = os.path.join(output_dir, filename)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2, ensure_ascii=False)
        print(f"Report archived to: {path}")

    return report


if __name__ == "__main__":
    run_scoring(user_id=os.environ.get("USER_ID", "anonymous"),
                user_name=os.environ.get("USER_NAME", "anonymous"),
                output_dir=os.path.join(PROJECT_ROOT, "reports"))
