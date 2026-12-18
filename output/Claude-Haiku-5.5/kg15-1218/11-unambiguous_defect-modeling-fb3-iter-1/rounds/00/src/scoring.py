"""Local scoring: runs unit tests and computes module pass rates and scores."""

from __future__ import annotations

import contextlib
import datetime as dt
import io
import json
import os
import unittest
from dataclasses import dataclass, field
from typing import List, Optional

TEST_FILE_PREFIX = "test_"
TEST_FILE_PATTERN = "test_*.py"


@dataclass
class UnitTestResult:
    """Outcome of a single unit test case."""
    test_id: str
    module_name: str
    passed: bool
    message: str = ""


@dataclass
class ModuleScore:
    """Pass statistics and score for one functional module."""
    module_name: str
    total_tests: int
    passed_tests: int
    pass_rate: float
    score: float

    def to_dict(self):
        return {
            "moduleName": self.module_name,
            "totalTests": self.total_tests,
            "passedTests": self.passed_tests,
            "passRate": self.pass_rate,
            "score": self.score,
        }


@dataclass
class Submission:
    """Identity of the user who ran the scoring."""
    employee_id: str
    name: str
    submitted_at: dt.datetime = field(default_factory=dt.datetime.now)

    def to_dict(self):
        return {
            "employeeId": self.employee_id,
            "name": self.name,
            "submittedAt": self.submitted_at.isoformat(timespec="seconds"),
        }


@dataclass
class ScoreReport:
    """Aggregated scoring report."""
    module_scores: List[ModuleScore]
    total_score: float
    generated_at: dt.datetime
    output_format: str
    submission: Optional[Submission] = None

    def to_dict(self):
        return {
            "totalScore": self.total_score,
            "generatedAt": self.generated_at.isoformat(timespec="seconds"),
            "outputFormat": self.output_format,
            "modules": [score.to_dict() for score in self.module_scores],
            "submission": self.submission.to_dict() if self.submission else None,
        }


def _iter_tests(suite):
    """Yield every individual test case contained in a (possibly nested) suite."""
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _iter_tests(item)
        else:
            yield item


def _module_name_from_id(test_id):
    """Derive the functional module name from a test id such as 'test_utils.TestX.test_y'."""
    head = test_id.split(".")[0]
    if head.startswith(TEST_FILE_PREFIX):
        head = head[len(TEST_FILE_PREFIX):]
    return head or "unknown"


def run_tests(tests_dir):
    """Discover and run every unit test under tests_dir, one test case at a time."""
    if not os.path.isdir(tests_dir):
        raise FileNotFoundError(f"tests directory not found: {tests_dir}")

    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=tests_dir, pattern=TEST_FILE_PATTERN,
                            top_level_dir=tests_dir)

    results = []
    for test in _iter_tests(suite):
        test_id = test.id()
        outcome = unittest.TestResult()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            test.run(outcome)
        passed = outcome.wasSuccessful() and not outcome.skipped
        message = ""
        problems = list(outcome.failures) + list(outcome.errors)
        if problems:
            lines = problems[0][1].strip().splitlines()
            message = lines[-1] if lines else ""
        elif outcome.skipped:
            message = "skipped"
        results.append(UnitTestResult(
            test_id=test_id,
            module_name=_module_name_from_id(test_id),
            passed=passed,
            message=message,
        ))
    return results


def compute_module_scores(results):
    """Group test results by module and compute pass rate and score (0-100) per module."""
    grouped = {}
    for result in results:
        grouped.setdefault(result.module_name, []).append(result)

    scores = []
    for module_name in sorted(grouped):
        items = grouped[module_name]
        total = len(items)
        passed = sum(1 for item in items if item.passed)
        pass_rate = passed / total if total else 0.0
        scores.append(ModuleScore(
            module_name=module_name,
            total_tests=total,
            passed_tests=passed,
            pass_rate=round(pass_rate, 4),
            score=round(pass_rate * 100.0, 2),
        ))
    return scores


def build_report(module_scores, output_format="text", submission=None):
    """Build a ScoreReport; the total score is the mean of module scores."""
    if module_scores:
        total = round(sum(score.score for score in module_scores) / len(module_scores), 2)
    else:
        total = 0.0
    return ScoreReport(
        module_scores=list(module_scores),
        total_score=total,
        generated_at=dt.datetime.now(),
        output_format=output_format,
        submission=submission,
    )


def run_scoring(tests_dir, output_format="text", submission=None):
    """Run the tests in tests_dir and return a full ScoreReport."""
    results = run_tests(tests_dir)
    scores = compute_module_scores(results)
    return build_report(scores, output_format=output_format, submission=submission), results


def format_text(report, results=None):
    """Render the report as human-readable text."""
    lines = []
    lines.append("=" * 60)
    lines.append("Local Score Report")
    lines.append("=" * 60)
    if report.submission:
        lines.append(f"Employee ID : {report.submission.employee_id}")
        lines.append(f"Name        : {report.submission.name}")
        lines.append(f"Submitted at: {report.submission.submitted_at.isoformat(timespec='seconds')}")
    lines.append(f"Generated at: {report.generated_at.isoformat(timespec='seconds')}")
    lines.append("-" * 60)
    lines.append(f"{'Module':<24}{'Passed':>10}{'Pass rate':>12}{'Score':>10}")
    for score in report.module_scores:
        ratio = f"{score.passed_tests}/{score.total_tests}"
        lines.append(f"{score.module_name:<24}{ratio:>10}{score.pass_rate * 100:>11.2f}%{score.score:>10.2f}")
    if not report.module_scores:
        lines.append("No tests found.")
    lines.append("-" * 60)
    lines.append(f"Total score: {report.total_score:.2f} / 100")
    if results:
        failed = [r for r in results if not r.passed]
        if failed:
            lines.append("")
            lines.append("Failed or skipped tests:")
            for item in failed:
                suffix = f" - {item.message}" if item.message else ""
                lines.append(f"  [FAIL] {item.test_id}{suffix}")
    lines.append("=" * 60)
    return "\n".join(lines)


def format_json(report):
    """Render the report as a JSON document."""
    return json.dumps(report.to_dict(), indent=2, ensure_ascii=False)
