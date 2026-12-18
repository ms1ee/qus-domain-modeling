"""Local scoring script.

Runs the unit tests of each functional module, computes per-module pass
rates and scores, and builds a total score report.
"""

import io
import json
import os
import sys
import unittest
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")
REPORTS_DIR = os.path.join(PROJECT_ROOT, "reports")
TOTAL_POSSIBLE_SCORE = 100.0


@dataclass(frozen=True)
class ModuleSpec:
    """A functional module whose tests live in tests/test_<key>.py."""

    name: str
    key: str

    @property
    def test_file_name(self) -> str:
        return f"test_{self.key}.py"


MODULE_SPECS = (
    ModuleSpec("Numeric Comparator", "compare_numbers"),
    ModuleSpec("Conditional Filter", "filter_data"),
    ModuleSpec("Dynamic Adder Generator", "create_adder"),
    ModuleSpec("Unique List Extractor", "extract_unique"),
    ModuleSpec("Recursive Replacer", "recursive_replace"),
    ModuleSpec("Batch Mapper & Replacer", "batch_map_replace"),
)


@dataclass
class ModuleScore:
    name: str
    test_file: str
    total_tests: int
    passed_tests: int
    passRate: float
    score: float
    note: str = ""


@dataclass
class ScoreReport:
    totalScore: float
    overallPassRate: float
    generatedAt: str
    employeeId: str
    name: str
    submissionId: str
    parameters: str = ""
    modules: list = field(default_factory=list)


def _ensure_import_path():
    if PROJECT_ROOT not in sys.path:
        sys.path.insert(0, PROJECT_ROOT)


def evaluate_module(spec: ModuleSpec, weight: float, tests_dir: str = TESTS_DIR) -> ModuleScore:
    """Run the tests of one module and compute its pass rate and score."""
    test_path = os.path.join(tests_dir, spec.test_file_name)
    if not os.path.isfile(test_path):
        return ModuleScore(
            name=spec.name,
            test_file=spec.test_file_name,
            total_tests=0,
            passed_tests=0,
            passRate=0.0,
            score=0.0,
            note="test file not found",
        )

    _ensure_import_path()
    loader = unittest.TestLoader()
    suite = loader.discover(
        start_dir=tests_dir,
        pattern=spec.test_file_name,
        top_level_dir=tests_dir,
    )
    stream = io.StringIO()
    result = unittest.TextTestRunner(stream=stream, verbosity=0).run(suite)

    total = result.testsRun
    failed = len(result.failures) + len(result.errors)
    skipped = len(result.skipped)
    passed = max(total - failed - skipped, 0)

    pass_rate = passed / total if total else 0.0
    score = round(pass_rate * weight, 2)

    if total == 0:
        note = "no tests found"
    elif failed or skipped:
        note = f"{len(result.failures)} failure(s), {len(result.errors)} error(s), {skipped} skipped"
    else:
        note = "all tests passed"

    return ModuleScore(
        name=spec.name,
        test_file=spec.test_file_name,
        total_tests=total,
        passed_tests=passed,
        passRate=round(pass_rate, 4),
        score=score,
        note=note,
    )


def compute_report(employee_id: str, name: str, tests_dir: str = TESTS_DIR,
                   parameters: str = "", submission_id: str = "") -> ScoreReport:
    """Evaluate all modules and build the total score report."""
    weight = TOTAL_POSSIBLE_SCORE / len(MODULE_SPECS)
    modules = [evaluate_module(spec, weight, tests_dir) for spec in MODULE_SPECS]

    total_score = round(sum(m.score for m in modules), 2)
    total_tests = sum(m.total_tests for m in modules)
    total_passed = sum(m.passed_tests for m in modules)
    overall = round(total_passed / total_tests, 4) if total_tests else 0.0

    return ScoreReport(
        totalScore=total_score,
        overallPassRate=overall,
        generatedAt=datetime.now(timezone.utc).isoformat(),
        employeeId=employee_id,
        name=name,
        submissionId=submission_id,
        parameters=parameters,
        modules=modules,
    )


def format_report(report: ScoreReport) -> str:
    """Return a human-readable text version of the report."""
    lines = [
        "=" * 64,
        "SCORE REPORT",
        "=" * 64,
        f"Employee ID   : {report.employeeId}",
        f"Name          : {report.name}",
        f"Submission ID : {report.submissionId}",
        f"Generated at  : {report.generatedAt}",
        "-" * 64,
        f"{'Module':<28}{'Passed/Total':>14}{'Pass Rate':>12}{'Score':>10}",
        "-" * 64,
    ]
    for m in report.modules:
        lines.append(
            f"{m.name:<28}{f'{m.passed_tests}/{m.total_tests}':>14}"
            f"{m.passRate * 100:>11.2f}%{m.score:>10.2f}"
        )
        if m.note and m.note != "all tests passed":
            lines.append(f"    note: {m.note}")
    lines.append("-" * 64)
    lines.append(f"Overall pass rate: {report.overallPassRate * 100:.2f}%")
    lines.append(f"TOTAL SCORE      : {report.totalScore:.2f} / {TOTAL_POSSIBLE_SCORE:.0f}")
    lines.append("=" * 64)
    return "\n".join(lines)


def write_report(report: ScoreReport, output_dir: str = REPORTS_DIR) -> str:
    """Save the report as JSON and return the file path."""
    os.makedirs(output_dir, exist_ok=True)
    payload = asdict(report)
    file_name = f"score_report_{report.submissionId or 'local'}.json"
    path = os.path.join(output_dir, file_name)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)
    return path
