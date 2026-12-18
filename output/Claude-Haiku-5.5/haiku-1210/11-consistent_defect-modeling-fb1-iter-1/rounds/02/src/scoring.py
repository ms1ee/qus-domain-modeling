"""Local scoring script: runs the unit tests and computes module pass rates and scores."""

import json
import sys
import unittest
from collections import OrderedDict
from datetime import datetime, timezone
from pathlib import Path

from src.models import ModulePassRate, ScoreReport, Submission, UserIdentity
from src.platform_info import PLATFORM_NAME, VERSION

PROJECT_ROOT = Path(__file__).resolve().parent.parent
TESTS_DIR = PROJECT_ROOT / "tests"
MODULE_PREFIX = "test_"
DEFAULT_REPORT_PATH = "score_report.json"


def _ensure_import_paths():
    for path in (str(PROJECT_ROOT), str(TESTS_DIR)):
        if path not in sys.path:
            sys.path.insert(0, path)


def discover_tests():
    """Discover all unit tests in the tests/ directory and return a TestSuite."""
    _ensure_import_paths()
    if not TESTS_DIR.is_dir():
        return unittest.TestSuite()
    loader = unittest.TestLoader()
    return loader.discover(start_dir=str(TESTS_DIR), top_level_dir=str(TESTS_DIR))


def _iter_cases(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _iter_cases(item)
        else:
            yield item


def _module_name(case):
    top = case.id().split(".")[0]
    if top.startswith(MODULE_PREFIX):
        return top[len(MODULE_PREFIX):]
    return top


def run_tests(suite=None):
    """Run every test case individually and return a list of ModulePassRate objects."""
    if suite is None:
        suite = discover_tests()
    counts = OrderedDict()
    for case in _iter_cases(suite):
        name = _module_name(case)
        if name not in counts:
            counts[name] = [0, 0]
        result = unittest.TestResult()
        case.run(result)
        counts[name][1] += 1
        if result.wasSuccessful() and not result.skipped:
            counts[name][0] += 1
    return [ModulePassRate(name, passed, total) for name, (passed, total) in counts.items()]


def build_report(identity=None, suite=None):
    """Run the tests and build a ScoreReport for the given user identity."""
    identity = identity or UserIdentity()
    rates = run_tests(suite)
    return ScoreReport(
        platform_name=PLATFORM_NAME,
        platform_version=VERSION,
        submission=Submission(submitted_by=identity),
        module_rates=rates,
        generated_at=datetime.now(timezone.utc),
    )


def write_report(report, path=DEFAULT_REPORT_PATH):
    """Write the report as JSON and return the path written."""
    path = Path(path)
    if str(path.parent) not in ("", "."):
        path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def format_report(report):
    """Return a human-readable text version of the report."""
    sub = report.submission.submitted_by
    lines = [
        f"{report.platform_name} v{report.platform_version}",
        f"Employee ID : {sub.employee_id}",
        f"Name        : {sub.name}",
        f"Submission  : {report.submission.submission_id}",
        f"Generated at: {report.generated_at.isoformat()}",
        "",
        f"{'Module':<30}{'Passed':>8}{'Total':>8}{'Pass Rate':>12}",
        "-" * 58,
    ]
    for rate in report.module_rates:
        lines.append(
            f"{rate.module_name:<30}{rate.passed_count:>8}{rate.total_count:>8}"
            f"{str(rate.pass_rate * 100) + '%':>12}"
        )
    if not report.module_rates:
        lines.append("(no tests found)")
    lines.append("-" * 58)
    lines.append(f"Total score: {report.total_score} / 100")
    return "\n".join(lines)
