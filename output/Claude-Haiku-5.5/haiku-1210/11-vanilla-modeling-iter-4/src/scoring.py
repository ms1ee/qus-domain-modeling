"""Local scoring: runs the unit tests, computes module pass rates and scores, and formats reports."""

import io
import json
import sys
import unittest
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterator, List, Optional, Tuple

from models import ModuleScore, ScoringReport, TestRun, User

# (module_id, display name, substring of the unittest TestCase class names belonging to the module)
MODULE_SPECS: Tuple[Tuple[str, str, str], ...] = (
    ("numeric_comparator", "Numeric Comparator", "CompareNumbers"),
    ("conditional_filter", "Conditional Filter", "FilterData"),
    ("dynamic_adder", "Dynamic Adder Generator", "CreateAdder"),
    ("unique_extractor", "Unique List Extractor", "ExtractUnique"),
    ("recursive_replacer", "Recursive Replacer", "RecursiveReplace"),
    ("batch_mapper", "Batch Mapper & Replacer", "BatchMapReplace"),
)

MAX_TOTAL_SCORE = 100.0


@dataclass
class TestOutcome:
    test_id: str
    class_name: str
    passed: bool
    message: str = ""


def _iter_tests(suite) -> Iterator[unittest.TestCase]:
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _iter_tests(item)
        else:
            yield item


def run_tests(tests_dir: Path, src_dir: Path) -> Tuple[List[TestOutcome], bool]:
    """Discover and run all unit tests in tests_dir.

    Returns:
        (outcomes, successful) where successful is True when unittest reports no failures or errors.
    """
    for path in (str(src_dir), str(tests_dir)):
        if path not in sys.path:
            sys.path.insert(0, path)

    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=str(tests_dir), pattern="test*.py")
    tests = list(_iter_tests(suite))

    runner = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0)
    result = runner.run(suite)

    failure_messages = {}
    for test, traceback_text in list(result.failures) + list(result.errors):
        lines = [line for line in traceback_text.strip().splitlines() if line.strip()]
        failure_messages[test.id()] = lines[-1] if lines else "failed"
    skipped_ids = {test.id() for test, _ in result.skipped}

    outcomes: List[TestOutcome] = []
    for test in tests:
        test_id = test.id()
        class_name = type(test).__name__
        if test_id in failure_messages:
            outcomes.append(TestOutcome(test_id, class_name, False, failure_messages[test_id]))
        elif test_id in skipped_ids:
            outcomes.append(TestOutcome(test_id, class_name, False, "skipped"))
        else:
            outcomes.append(TestOutcome(test_id, class_name, True, ""))
    return outcomes, result.wasSuccessful()


def evaluate_modules(outcomes: List[TestOutcome]) -> List[ModuleScore]:
    """Compute pass rate and score for each module. Each module carries an equal share of 100 points."""
    per_module_max = MAX_TOTAL_SCORE / len(MODULE_SPECS)
    scores: List[ModuleScore] = []
    for module_id, display_name, keyword in MODULE_SPECS:
        matched = [outcome for outcome in outcomes if keyword in outcome.class_name]
        total = len(matched)
        passed = sum(1 for outcome in matched if outcome.passed)
        rate = passed / total if total else 0.0
        scores.append(
            ModuleScore(
                module_id=module_id,
                name=display_name,
                total_tests=total,
                passed_tests=passed,
                pass_rate=round(rate, 4),
                score=round(rate * per_module_max, 2),
            )
        )
    return scores


def build_report(
    user: Optional[User],
    outcomes: List[TestOutcome],
    run: Optional[TestRun],
    output_format: str = "text",
) -> ScoringReport:
    """Build a ScoringReport from test outcomes."""
    module_scores = evaluate_modules(outcomes)
    total_score = round(sum(score.score for score in module_scores), 2)
    return ScoringReport(
        report_id=uuid.uuid4().hex,
        generated_at=datetime.now(),
        total_score=total_score,
        output_format=output_format,
        module_scores=module_scores,
        user=user,
        run=run,
    )


def format_report_text(report: ScoringReport) -> str:
    """Render the report as a human-readable table."""
    lines = ["=" * 72, "Local Score Report", "=" * 72]
    if report.user:
        lines.append(f"Employee ID : {report.user.employee_id}")
        lines.append(f"Name        : {report.user.name}")
    else:
        lines.append("Employee ID : (not provided)")
        lines.append("Name        : (not provided)")
    lines.append(f"Report ID   : {report.report_id}")
    lines.append(f"Generated   : {report.generated_at.isoformat(timespec='seconds')}")
    if report.run:
        lines.append(f"Run ID      : {report.run.run_id}")
        lines.append(f"Run status  : {report.run.status}")
    lines.append("-" * 72)
    header = f"{'Module':<28}{'Tests':>7}{'Passed':>8}{'Pass Rate':>12}{'Score':>10}"
    lines.append(header)
    lines.append("-" * 72)
    for score in report.module_scores:
        lines.append(
            f"{score.name:<28}{score.total_tests:>7}{score.passed_tests:>8}"
            f"{score.pass_rate * 100:>11.2f}%{score.score:>10.2f}"
        )
    lines.append("-" * 72)
    lines.append(f"Total score: {report.total_score:.2f} / {MAX_TOTAL_SCORE:.0f}")
    lines.append("=" * 72)
    return "\n".join(lines)


def format_report(report: ScoringReport, output_format: str = "text") -> str:
    """Render the report in the requested format ('text' or 'json')."""
    if output_format == "json":
        return json.dumps(report.to_dict(), indent=2, ensure_ascii=False)
    if output_format == "text":
        return format_report_text(report)
    raise ValueError(f"unsupported output format: {output_format}")
