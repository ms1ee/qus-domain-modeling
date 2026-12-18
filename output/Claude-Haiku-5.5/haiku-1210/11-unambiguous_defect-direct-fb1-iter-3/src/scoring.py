"""Local scoring: runs unit tests and computes per-module pass rates and scores."""

import datetime
import json
import os
import sys
import unittest
from typing import Any, Dict, Iterator, List, Optional

MODULE_PREFIX = "test_"


def _flatten(suite: unittest.TestSuite) -> Iterator[unittest.TestCase]:
    """Yield every individual TestCase from a (possibly nested) suite."""
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _flatten(item)
        else:
            yield item


def _module_name(test: unittest.TestCase) -> str:
    """Map a test case to its module name, e.g. test_utils -> utils."""
    module = test.__class__.__module__.split(".")[-1]
    if module.startswith(MODULE_PREFIX):
        return module[len(MODULE_PREFIX):]
    return module


def _run_single(test: unittest.TestCase) -> bool:
    """Run one test case silently and return True if it passed."""
    result = unittest.TestResult()
    test.run(result)
    return not result.failures and not result.errors


def run_scoring(project_root: str, tests_dir: str,
                user_id: Optional[str] = None,
                name: Optional[str] = None) -> Dict[str, Any]:
    """Discover and run all tests, returning a score report dictionary.

    Each module's score is its pass rate * 100. The total score is the
    average of module scores, so every module carries equal weight.
    """
    src_dir = os.path.join(project_root, "src")
    for path in (src_dir, tests_dir):
        if path not in sys.path:
            sys.path.insert(0, path)

    if os.path.isdir(tests_dir):
        suite = unittest.TestLoader().discover(
            start_dir=tests_dir, pattern="test_*.py", top_level_dir=tests_dir
        )
    else:
        suite = unittest.TestSuite()

    modules: Dict[str, Dict[str, Any]] = {}
    for test in _flatten(suite):
        mod = _module_name(test)
        stats = modules.setdefault(mod, {"total": 0, "passed": 0})
        stats["total"] += 1
        if _run_single(test):
            stats["passed"] += 1

    module_reports: Dict[str, Dict[str, Any]] = {}
    for mod in sorted(modules):
        total = modules[mod]["total"]
        passed = modules[mod]["passed"]
        rate = passed / total if total else 0.0
        module_reports[mod] = {
            "total": total,
            "passed": passed,
            "pass_rate": round(rate, 4),
            "score": round(rate * 100, 2),
        }

    if module_reports:
        total_score = sum(m["score"] for m in module_reports.values()) / len(module_reports)
    else:
        total_score = 0.0

    return {
        "user_id": user_id,
        "name": name,
        "generated_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "modules": module_reports,
        "total_score": round(total_score, 2),
    }


def format_report(report: Dict[str, Any]) -> str:
    """Render a score report as a human-readable text table."""
    lines: List[str] = []
    lines.append("=" * 56)
    lines.append("Score Report")
    lines.append(f"User ID : {report.get('user_id') or '-'}")
    lines.append(f"Name    : {report.get('name') or '-'}")
    lines.append(f"Time    : {report['generated_at']}")
    lines.append("-" * 56)
    lines.append(f"{'Module':<20}{'Passed':>10}{'Total':>10}{'Score':>14}")
    for mod, info in report["modules"].items():
        lines.append(
            f"{mod:<20}{info['passed']:>10}{info['total']:>10}{info['score']:>14.2f}"
        )
    lines.append("-" * 56)
    lines.append(f"Total score: {report['total_score']:.2f} / 100")
    lines.append("=" * 56)
    return "\n".join(lines)


def save_report(report: Dict[str, Any], path: str) -> str:
    """Write the report as JSON, creating parent directories as needed."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2, ensure_ascii=False)
    return path
