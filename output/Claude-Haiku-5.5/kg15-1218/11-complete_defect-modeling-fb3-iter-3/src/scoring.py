"""Local scoring script.

Runs the unit tests in ``tests/``, computes per-module pass rates and scores,
and produces a ScoreReport that can be printed or archived as JSON.
"""

import io
import json
import sys
import unittest
import uuid
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Optional

from src.models import ModuleScore, ScoreReport, User

PROJECT_ROOT = Path(__file__).resolve().parent.parent
TESTS_DIR = PROJECT_ROOT / "tests"
REPORTS_DIR = PROJECT_ROOT / "reports"

FUNCTIONAL_MODULES = (
    "compare_numbers",
    "filter_data",
    "create_adder",
    "extract_unique",
    "recursive_replace",
    "batch_map_replace",
)


def _ensure_project_on_path():
    root = str(PROJECT_ROOT)
    if root not in sys.path:
        sys.path.insert(0, root)


def _flatten(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _flatten(item)
        else:
            yield item


def discover_tests(tests_dir=TESTS_DIR):
    """Discover unit tests (``test_*.py``) in ``tests_dir``."""
    _ensure_project_on_path()
    tests_dir = Path(tests_dir)
    if not tests_dir.is_dir():
        return unittest.TestSuite()
    loader = unittest.TestLoader()
    return loader.discover(
        start_dir=str(tests_dir),
        pattern="test_*.py",
        top_level_dir=str(tests_dir),
    )


def run_tests(tests_dir=TESTS_DIR, verbosity=1, stream=None):
    """Run all unit tests and return the unittest result object."""
    suite = discover_tests(tests_dir)
    runner = unittest.TextTestRunner(stream=stream or sys.stdout, verbosity=verbosity)
    return runner.run(suite)


def _module_for_test(test_id):
    method = test_id.split(".")[-1]
    for module in FUNCTIONAL_MODULES:
        if method.startswith("test_" + module):
            return module
    return None


def compute_module_scores(tests_dir=TESTS_DIR):
    """Return two dicts (totals, passed) keyed by functional module name."""
    suite = discover_tests(tests_dir)
    cases = list(_flatten(suite))

    totals = {m: 0 for m in FUNCTIONAL_MODULES}
    passed = {m: 0 for m in FUNCTIONAL_MODULES}
    owners = {}
    for case in cases:
        module = _module_for_test(case.id())
        if module is not None:
            totals[module] += 1
            owners[case.id()] = module

    result = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(suite)
    failed_ids = set()
    for case, _ in result.failures + result.errors:
        base = getattr(case, "test_case", case)
        failed_ids.add(base.id())

    for case in cases:
        module = owners.get(case.id())
        if module is not None and case.id() not in failed_ids:
            passed[module] += 1
    return totals, passed


def generate_score_report(user: Optional[User] = None, tests_dir=TESTS_DIR,
                          submission_id: Optional[str] = None) -> ScoreReport:
    """Run tests and build a ScoreReport with per-module and total scores."""
    totals, passed = compute_module_scores(tests_dir)
    module_scores = []
    for module in FUNCTIONAL_MODULES:
        total = totals[module]
        ok = passed[module]
        rate = (Decimal(ok) / Decimal(total)) if total else Decimal("0")
        rate = rate.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
        score = (rate * Decimal(100)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        module_scores.append(ModuleScore(
            moduleName=module,
            totalTests=total,
            passedTests=ok,
            passRate=rate,
            score=score,
        ))

    if module_scores:
        average = sum((s.score for s in module_scores), Decimal("0")) / Decimal(len(module_scores))
    else:
        average = Decimal("0")
    total_score = average.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    return ScoreReport(
        reportId=uuid.uuid4().hex,
        totalScore=total_score,
        generatedAt=datetime.now(),
        moduleScores=module_scores,
        submissionId=submission_id,
        user=user,
    )


def format_report(report: ScoreReport) -> str:
    """Return a human-readable text representation of a score report."""
    lines = [
        "=" * 60,
        "Local Score Report",
        "=" * 60,
        f"Report ID    : {report.reportId}",
    ]
    if report.submissionId:
        lines.append(f"Submission ID: {report.submissionId}")
    if report.user:
        lines.append(f"Employee ID  : {report.user.employeeId}")
        lines.append(f"Name         : {report.user.name}")
    lines.append(f"Generated at : {report.generatedAt.isoformat(timespec='seconds')}")
    lines.append("-" * 60)
    lines.append(f"{'Module':<22}{'Passed':>8}{'Total':>8}{'Pass rate':>12}{'Score':>10}")
    for ms in report.moduleScores:
        pct = (ms.passRate * 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        lines.append(
            f"{ms.moduleName:<22}{ms.passedTests:>8}{ms.totalTests:>8}"
            f"{str(pct) + '%':>12}{str(ms.score):>10}"
        )
    lines.append("-" * 60)
    lines.append(f"Total score  : {report.totalScore} / 100")
    lines.append("=" * 60)
    return "\n".join(lines)


def save_report(report: ScoreReport, directory=REPORTS_DIR) -> Path:
    """Archive the report as JSON in ``directory`` and return the file path."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    name_part = report.user.employeeId if report.user else "anonymous"
    safe_name = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in name_part)
    path = directory / f"score_{safe_name}_{report.reportId}.json"
    path.write_text(json.dumps(report.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def main(argv=None):
    """Stand-alone entry point for the scoring script."""
    import argparse

    parser = argparse.ArgumentParser(description="Run tests and compute local score.")
    parser.add_argument("--employee-id", default=None, help="Employee ID")
    parser.add_argument("--name", default=None, help="Participant name")
    parser.add_argument("--output", default=None, help="Path of the JSON report file")
    args = parser.parse_args(argv)

    user = User(employeeId=args.employee_id, name=args.name) if args.employee_id else None
    report = generate_score_report(user=user)
    print(format_report(report))
    path = Path(args.output) if args.output else None
    if path is not None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8")
    else:
        path = save_report(report)
    print(f"Report saved to: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
