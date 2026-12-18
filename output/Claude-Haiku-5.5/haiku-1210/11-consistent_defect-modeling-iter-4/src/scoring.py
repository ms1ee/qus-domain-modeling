"""Local scoring script.

Runs the unit tests in the tests/ directory, groups the results by functional
module, computes per-module pass rates and scores, aggregates a total score,
and produces text/JSON reports. Reports can be archived per participant.
"""

import io
import json
import os
import re
import sys
import unittest
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import List, Optional, Tuple

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS_DIR_NAME = "tests"
ARCHIVE_DIR_NAME = "archive"

# Functional module name -> unit test class name that verifies it.
MODULE_TEST_CLASSES = {
    "Numeric Comparator": "TestCompareNumbers",
    "Conditional Filter": "TestFilterData",
    "Dynamic Adder Generator": "TestCreateAdder",
    "Unique List Extractor": "TestExtractUnique",
    "Recursive Replacer": "TestRecursiveReplace",
    "Batch Mapper & Replacer": "TestBatchMapReplace",
}


@dataclass
class TestOutcome:
    test_id: str
    name: str
    scenario_type: str
    test_class: str
    passed: bool


@dataclass
class ModuleScore:
    module_name: str
    total_tests: int
    passed_tests: int
    pass_rate: float
    score: float


@dataclass
class ScoreReport:
    total_score: float
    generated_at: str
    output_format: str
    module_scores: List[ModuleScore] = field(default_factory=list)
    employee_id: Optional[str] = None
    name: Optional[str] = None
    tests_run: int = 0
    tests_failed: int = 0


def _flatten(suite):
    """Yield every individual test case contained in a (nested) suite."""
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _flatten(item)
        else:
            yield item


def _scenario_type(method_name):
    """Infer the scenario type (normal / abnormal / boundary) from a test method name."""
    lowered = method_name.lower()
    if "boundary" in lowered:
        return "boundary"
    if any(key in lowered for key in ("error", "invalid", "raise", "abnormal", "bad", "type")):
        return "abnormal"
    return "normal"


def run_tests(project_root=PROJECT_ROOT, stream=None, verbosity=1):
    """Discover and run the unit tests under <project_root>/tests.

    Returns:
        A tuple (unittest.TestResult, list of TestOutcome).
    """
    if project_root not in sys.path:
        sys.path.insert(0, project_root)

    tests_dir = os.path.join(project_root, TESTS_DIR_NAME)
    if os.path.isdir(tests_dir):
        suite = unittest.defaultTestLoader.discover(
            start_dir=tests_dir, pattern="test*.py", top_level_dir=project_root
        )
    else:
        suite = unittest.TestSuite()

    runner = unittest.TextTestRunner(
        stream=stream if stream is not None else io.StringIO(),
        verbosity=verbosity,
    )
    result = runner.run(suite)

    failing_ids = {
        test.id()
        for test, _ in list(result.failures) + list(result.errors) + list(result.skipped)
    }

    outcomes = []
    for test in _flatten(suite):
        test_id = test.id()
        method_name = test_id.rsplit(".", 1)[-1]
        outcomes.append(
            TestOutcome(
                test_id=test_id,
                name=method_name,
                scenario_type=_scenario_type(method_name),
                test_class=type(test).__name__,
                passed=test_id not in failing_ids,
            )
        )
    return result, outcomes


def compute_module_scores(outcomes):
    """Compute a ModuleScore for each functional module.

    pass_rate is a fraction in [0, 1]; score is pass_rate * 100 rounded to 2 decimals.
    A module without tests scores 0.
    """
    scores = []
    for module_name, class_name in MODULE_TEST_CLASSES.items():
        related = [o for o in outcomes if o.test_class == class_name]
        total = len(related)
        passed = sum(1 for o in related if o.passed)
        rate = passed / total if total else 0.0
        scores.append(
            ModuleScore(
                module_name=module_name,
                total_tests=total,
                passed_tests=passed,
                pass_rate=round(rate, 4),
                score=round(rate * 100, 2),
            )
        )
    return scores


def evaluate(project_root=PROJECT_ROOT, employee_id=None, name=None,
             output_format="text", stream=None):
    """Run tests and build a ScoreReport.

    The total score is the mean of the module scores (0-100).
    """
    if output_format not in ("text", "json"):
        raise ValueError("output_format must be 'text' or 'json'")
    _, outcomes = run_tests(project_root=project_root, stream=stream, verbosity=1)
    module_scores = compute_module_scores(outcomes)
    total = (
        round(sum(m.score for m in module_scores) / len(module_scores), 2)
        if module_scores else 0.0
    )
    return ScoreReport(
        total_score=total,
        generated_at=datetime.now().isoformat(timespec="seconds"),
        output_format=output_format,
        module_scores=module_scores,
        employee_id=employee_id,
        name=name,
        tests_run=len(outcomes),
        tests_failed=sum(1 for o in outcomes if not o.passed),
    )


def format_report(report):
    """Render a ScoreReport as text or JSON according to report.output_format."""
    if report.output_format == "json":
        return json.dumps(asdict(report), indent=2, ensure_ascii=False)

    line = "=" * 72
    lines = [
        line,
        "Data Processing Platform - Score Report",
        line,
        "Name: {}".format(report.name or "N/A"),
        "Employee ID: {}".format(report.employee_id or "N/A"),
        "Generated at: {}".format(report.generated_at),
        "Tests run: {}, failed: {}".format(report.tests_run, report.tests_failed),
        "",
        "{:<28}{:>8}{:>8}{:>12}{:>10}".format("Module", "Tests", "Passed", "Pass Rate", "Score"),
        "-" * 72,
    ]
    for m in report.module_scores:
        lines.append(
            "{:<28}{:>8}{:>8}{:>11.2f}%{:>10.2f}".format(
                m.module_name, m.total_tests, m.passed_tests, m.pass_rate * 100, m.score
            )
        )
    lines.append("-" * 72)
    lines.append("Total score: {:.2f} / 100".format(report.total_score))
    lines.append(line)
    return "\n".join(lines)


def _safe_part(text):
    """Make a string safe for use in a file name."""
    return re.sub(r"[^A-Za-z0-9_-]", "_", text)


def archive_report(report, archive_dir=None):
    """Write the report as JSON into the archive directory.

    Returns:
        The path of the archived file.
    """
    if archive_dir is None:
        archive_dir = os.path.join(PROJECT_ROOT, ARCHIVE_DIR_NAME)
    os.makedirs(archive_dir, exist_ok=True)
    who = _safe_part(report.employee_id) if report.employee_id else "anonymous"
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    path = os.path.join(archive_dir, "{}_{}.json".format(who, stamp))
    payload = asdict(report)
    payload["output_format"] = "json"
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)
    return path
