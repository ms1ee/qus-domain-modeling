"""Local scoring: runs unit tests per module and reports pass rates and scores."""

import datetime
import io
import json
import os
import unittest
from dataclasses import dataclass, asdict, field
from typing import List, Optional


@dataclass
class ModuleScore:
    module: str
    test_file: str
    total: int = 0
    passed: int = 0
    failed: int = 0
    errors: int = 0
    skipped: int = 0
    pass_rate: float = 0.0
    score: float = 0.0


@dataclass
class ScoreReport:
    user_id: Optional[str]
    user_name: Optional[str]
    timestamp: str
    modules: List[ModuleScore] = field(default_factory=list)
    total_tests: int = 0
    total_passed: int = 0
    total_score: float = 0.0


def discover_test_files(tests_dir):
    """Return sorted list of test_*.py file names in tests_dir."""
    if not os.path.isdir(tests_dir):
        return []
    return sorted(
        name
        for name in os.listdir(tests_dir)
        if name.startswith("test_") and name.endswith(".py")
    )


def run_module_tests(tests_dir, test_file):
    """Run the tests in one test file and return a ModuleScore."""
    module = test_file[len("test_"):-len(".py")]
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=tests_dir, pattern=test_file)
    stream = io.StringIO()
    runner = unittest.TextTestRunner(stream=stream, verbosity=0)
    result = runner.run(suite)

    total = result.testsRun
    failed = len(result.failures)
    errors = len(result.errors)
    skipped = len(result.skipped)
    passed = max(total - failed - errors - skipped, 0)
    pass_rate = (passed / total * 100.0) if total else 0.0

    return ModuleScore(
        module=module,
        test_file=test_file,
        total=total,
        passed=passed,
        failed=failed,
        errors=errors,
        skipped=skipped,
        pass_rate=round(pass_rate, 2),
        score=round(pass_rate, 2),
    )


def build_report(tests_dir, user_id=None, user_name=None):
    """Run all module tests and build a ScoreReport.

    Each module contributes equally; the total score is the mean of module scores.
    """
    report = ScoreReport(
        user_id=user_id,
        user_name=user_name,
        timestamp=datetime.datetime.now().isoformat(timespec="seconds"),
    )
    for test_file in discover_test_files(tests_dir):
        report.modules.append(run_module_tests(tests_dir, test_file))

    report.total_tests = sum(m.total for m in report.modules)
    report.total_passed = sum(m.passed for m in report.modules)
    if report.modules:
        report.total_score = round(
            sum(m.score for m in report.modules) / len(report.modules), 2
        )
    return report


def format_report(report):
    """Return a human-readable text report."""
    lines = []
    lines.append("=" * 60)
    lines.append("Score Report")
    lines.append(f"User ID  : {report.user_id or '-'}")
    lines.append(f"Name     : {report.user_name or '-'}")
    lines.append(f"Time     : {report.timestamp}")
    lines.append("=" * 60)
    if not report.modules:
        lines.append("No test files found.")
    else:
        header = f"{'Module':<20}{'Total':>8}{'Passed':>8}{'Failed':>8}{'Errors':>8}{'Rate%':>9}{'Score':>9}"
        lines.append(header)
        lines.append("-" * len(header))
        for m in report.modules:
            lines.append(
                f"{m.module:<20}{m.total:>8}{m.passed:>8}{m.failed:>8}"
                f"{m.errors:>8}{m.pass_rate:>9.2f}{m.score:>9.2f}"
            )
        lines.append("-" * len(header))
        lines.append(
            f"Total tests passed: {report.total_passed}/{report.total_tests}"
        )
    lines.append(f"TOTAL SCORE: {report.total_score:.2f} / 100")
    lines.append("=" * 60)
    return "\n".join(lines)


def save_report(report, path):
    """Write the report as JSON to path."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(asdict(report), fh, indent=2, ensure_ascii=False)
