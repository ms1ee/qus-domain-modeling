"""Local scoring: runs per-module unit tests and computes pass rates and scores."""

import io
import json
import os
import re
import unittest
from datetime import datetime

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")


def discover_modules(tests_dir=TESTS_DIR):
    """Return sorted module names derived from tests/test_<module>.py files."""
    if not os.path.isdir(tests_dir):
        return []
    modules = []
    for name in os.listdir(tests_dir):
        match = re.fullmatch(r"test_(\w+)\.py", name)
        if match:
            modules.append(match.group(1))
    return sorted(modules)


def run_module_tests(module_name, tests_dir=TESTS_DIR):
    """Run the tests of one module and return a result dictionary."""
    loader = unittest.TestLoader()
    try:
        suite = loader.discover(
            start_dir=tests_dir,
            pattern=f"test_{module_name}.py",
            top_level_dir=tests_dir,
        )
    except Exception as exc:  # import errors etc.
        return {
            "module": module_name,
            "total": 0,
            "passed": 0,
            "failed": 0,
            "skipped": 0,
            "pass_rate": 0.0,
            "score": 0.0,
            "error": str(exc),
        }

    buffer = io.StringIO()
    runner = unittest.TextTestRunner(stream=buffer, verbosity=0)
    result = runner.run(suite)

    total = result.testsRun
    failed = len(result.failures) + len(result.errors)
    skipped = len(result.skipped)
    passed = max(total - failed - skipped, 0)
    pass_rate = (passed / total) if total else 0.0
    return {
        "module": module_name,
        "total": total,
        "passed": passed,
        "failed": failed,
        "skipped": skipped,
        "pass_rate": round(pass_rate, 4),
        "score": round(pass_rate * 100, 2),
        "error": None,
    }


def score_all(tests_dir=TESTS_DIR):
    """Run all module tests and compute the total score (mean of module scores)."""
    modules = discover_modules(tests_dir)
    details = [run_module_tests(m, tests_dir) for m in modules]
    if details:
        total_score = round(sum(d["score"] for d in details) / len(details), 2)
    else:
        total_score = 0.0
    return {
        "modules": details,
        "total_score": total_score,
    }


def build_report(report, employee_id=None, name=None):
    """Build a human-readable report string."""
    lines = []
    lines.append("=" * 60)
    lines.append("Local Score Report")
    lines.append(f"Time        : {datetime.now().isoformat(timespec='seconds')}")
    lines.append(f"Employee ID : {employee_id or 'N/A'}")
    lines.append(f"Name        : {name or 'N/A'}")
    lines.append("-" * 60)
    lines.append(f"{'Module':<16}{'Total':>8}{'Passed':>8}{'Failed':>8}{'Skipped':>9}{'Score':>10}")
    for d in report["modules"]:
        lines.append(
            f"{d['module']:<16}{d['total']:>8}{d['passed']:>8}"
            f"{d['failed']:>8}{d['skipped']:>9}{d['score']:>10.2f}"
        )
        if d.get("error"):
            lines.append(f"  ! error: {d['error']}")
    if not report["modules"]:
        lines.append("No test modules found.")
    lines.append("-" * 60)
    lines.append(f"Total Score : {report['total_score']:.2f} / 100")
    lines.append("=" * 60)
    return "\n".join(lines)


def save_report(report, path, employee_id=None, name=None):
    """Write the report as JSON to path, including identity information."""
    payload = {
        "employee_id": employee_id,
        "name": name,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        **report,
    }
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)
    return path
