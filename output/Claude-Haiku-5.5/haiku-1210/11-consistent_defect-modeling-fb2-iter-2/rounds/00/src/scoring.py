"""Local test execution and score reporting.

Runs the unit tests located in the ``tests/`` directory, groups the results
by functional module (derived from the test file name ``test_<module>.py``),
and produces per-module pass rates, scores and an overall total score.
"""

import json
import sys
import unittest
import uuid
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_TESTS_DIR = PROJECT_ROOT / "tests"
TEST_PREFIX = "test_"


@dataclass
class ModuleScore:
    moduleName: str
    passed: int
    total: int
    passRate: float
    score: float


@dataclass
class ScoreReport:
    totalScore: float
    generatedAt: str
    outputFormat: str
    submissionId: str
    employeeId: str
    name: str
    identityTag: str
    modules: List[ModuleScore] = field(default_factory=list)

    def to_dict(self):
        return asdict(self)


def _iter_cases(suite):
    """Yield every TestCase contained (recursively) in a test suite."""
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _iter_cases(item)
        else:
            yield item


def _module_name_of(case):
    """Derive the functional module name from a test case's module."""
    module = type(case).__module__.rsplit(".", 1)[-1]
    if module.startswith(TEST_PREFIX):
        module = module[len(TEST_PREFIX):]
    return module


def run_tests(tests_dir=None):
    """Discover and run all tests in ``tests_dir``.

    Returns a dict mapping module name -> list of booleans, one per test
    case (True if the case passed).
    """
    tests_path = Path(tests_dir) if tests_dir is not None else DEFAULT_TESTS_DIR
    tests_path = tests_path.resolve()
    results: Dict[str, List[bool]] = {}
    if not tests_path.is_dir():
        return results

    if str(PROJECT_ROOT) not in sys.path:
        sys.path.insert(0, str(PROJECT_ROOT))
    if str(tests_path) not in sys.path:
        sys.path.insert(0, str(tests_path))

    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=str(tests_path), pattern="test_*.py")

    for case in _iter_cases(suite):
        case_result = unittest.TestResult()
        case.run(case_result)
        passed = case_result.wasSuccessful()
        results.setdefault(_module_name_of(case), []).append(passed)
    return results


def compute_module_scores(results):
    """Convert raw per-test results into ModuleScore objects (sorted by name)."""
    scores = []
    for module_name in sorted(results):
        outcomes = results[module_name]
        total = len(outcomes)
        passed = sum(1 for outcome in outcomes if outcome)
        pass_rate = (passed / total) if total else 0.0
        scores.append(ModuleScore(
            moduleName=module_name,
            passed=passed,
            total=total,
            passRate=round(pass_rate, 4),
            score=round(pass_rate * 100.0, 2),
        ))
    return scores


def _sanitize_tag(text):
    cleaned = "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in text)
    return cleaned or "anonymous"


def build_report(results, employee_id="", name="", output_format="text"):
    """Build a ScoreReport from raw results and identity information."""
    modules = compute_module_scores(results)
    total_score = round(
        sum(m.score for m in modules) / len(modules), 2) if modules else 0.0
    identity_parts = [part for part in (employee_id, name) if part]
    identity_tag = _sanitize_tag("_".join(identity_parts)) if identity_parts else "anonymous"
    return ScoreReport(
        totalScore=total_score,
        generatedAt=datetime.now().isoformat(timespec="seconds"),
        outputFormat=output_format,
        submissionId=uuid.uuid4().hex[:12],
        employeeId=employee_id or "",
        name=name or "",
        identityTag=identity_tag,
        modules=modules,
    )


def format_text(report):
    """Render a ScoreReport as human-readable text."""
    lines = [
        "=" * 60,
        "Local Score Report",
        "=" * 60,
        f"Submission ID : {report.submissionId}",
        f"Employee ID   : {report.employeeId or '-'}",
        f"Name          : {report.name or '-'}",
        f"Identity Tag  : {report.identityTag}",
        f"Generated At  : {report.generatedAt}",
        "-" * 60,
        f"{'Module':<24}{'Passed':>8}{'Total':>8}{'PassRate':>11}{'Score':>9}",
        "-" * 60,
    ]
    if not report.modules:
        lines.append("No tests found.")
    for m in report.modules:
        lines.append(
            f"{m.moduleName:<24}{m.passed:>8}{m.total:>8}"
            f"{m.passRate * 100:>10.2f}%{m.score:>9.2f}")
    lines.append("-" * 60)
    lines.append(f"Total Score: {report.totalScore:.2f} / 100")
    lines.append("=" * 60)
    return "\n".join(lines)


def format_json(report):
    """Render a ScoreReport as a JSON string."""
    return json.dumps(report.to_dict(), indent=2, ensure_ascii=False)


def write_report(report, path):
    """Write the report to ``path`` using the report's output format."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    content = format_json(report) if report.outputFormat == "json" else format_text(report)
    target.write_text(content + "\n", encoding="utf-8")
    return target


def evaluate(tests_dir=None, employee_id="", name="", output_format="text",
             output_path=None):
    """Run tests, build the report, optionally persist it, and return it."""
    results = run_tests(tests_dir)
    report = build_report(results, employee_id=employee_id, name=name,
                          output_format=output_format)
    if output_path:
        write_report(report, output_path)
    return report, results


def all_passed(results):
    """Return True when at least one test ran and every test passed."""
    outcomes = [o for values in results.values() for o in values]
    return bool(outcomes) and all(outcomes)
