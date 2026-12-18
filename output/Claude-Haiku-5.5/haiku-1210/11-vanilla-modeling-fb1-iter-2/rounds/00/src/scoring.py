"""Local scoring script.

Runs the unit tests in the project-level ``tests/`` directory, groups the
results by functional module, computes pass rates and scores, and optionally
writes a JSON score report.
"""

import io
import json
import os
import re
import sys
import unittest
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import List, Optional

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")
DEFAULT_REPORT_DIR = os.path.join(PROJECT_ROOT, "reports")

if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

# (functional module name, test file name under tests/)
FUNCTIONAL_MODULES = [
    ("Numeric Comparator", "test_compare_numbers.py"),
    ("Conditional Filter", "test_filter_data.py"),
    ("Dynamic Adder Generator", "test_create_adder.py"),
    ("Unique List Extractor", "test_extract_unique.py"),
    ("Recursive Replacer", "test_recursive_replace.py"),
    ("Batch Mapper & Replacer", "test_batch_map_replace.py"),
]


@dataclass
class ModuleScore:
    module_name: str
    tests_run: int
    passed: int
    pass_rate: float
    score: float


@dataclass
class ScoreReport:
    total_score: float
    generated_at: datetime
    submission_id: str
    submitted_at: datetime
    employee_id: Optional[str] = None
    name: Optional[str] = None
    modules: List[ModuleScore] = field(default_factory=list)
    report_path: Optional[str] = None

    def to_dict(self):
        return {
            "totalScore": self.total_score,
            "generatedAt": self.generated_at.isoformat(),
            "submissionId": self.submission_id,
            "submittedAt": self.submitted_at.isoformat(),
            "employeeId": self.employee_id,
            "name": self.name,
            "modules": [
                {
                    "moduleName": m.module_name,
                    "testsRun": m.tests_run,
                    "passed": m.passed,
                    "passRate": m.pass_rate,
                    "score": m.score,
                }
                for m in self.modules
            ],
        }


def _discover_suite(file_name):
    """Discover the tests of one test file. Missing files yield an empty suite."""
    if not os.path.isdir(TESTS_DIR):
        return unittest.TestSuite()
    loader = unittest.TestLoader()
    return loader.discover(
        start_dir=TESTS_DIR,
        pattern=file_name,
        top_level_dir=TESTS_DIR,
    )


def evaluate_module(module_name, file_name):
    """Run the tests for one functional module and compute its score."""
    suite = _discover_suite(file_name)
    runner = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0)
    result = runner.run(suite)

    total = result.testsRun
    failed = len(result.failures) + len(result.errors)
    skipped = len(result.skipped)
    passed = max(total - failed - skipped, 0)
    pass_rate = passed / total if total else 0.0
    return ModuleScore(
        module_name=module_name,
        tests_run=total,
        passed=passed,
        pass_rate=round(pass_rate, 4),
        score=round(pass_rate * 100, 2),
    )


def compute_module_scores():
    return [evaluate_module(name, file_name) for name, file_name in FUNCTIONAL_MODULES]


def compute_total_score(modules):
    """Equal-weight average of the module scores (0-100)."""
    if not modules:
        return 0.0
    return round(sum(m.score for m in modules) / len(modules), 2)


def _sanitize(text):
    return re.sub(r"[^A-Za-z0-9_\-]", "_", text)


def generate_report(employee_id=None, name=None, modules=None):
    """Build a ScoreReport, running the tests if no module scores are given."""
    if modules is None:
        modules = compute_module_scores()
    now = datetime.now(timezone.utc)
    return ScoreReport(
        total_score=compute_total_score(modules),
        generated_at=now,
        submission_id=uuid.uuid4().hex,
        submitted_at=now,
        employee_id=employee_id,
        name=name,
        modules=modules,
    )


def save_report(report, output_dir=None):
    """Write the report as JSON and return the file path."""
    output_dir = output_dir or DEFAULT_REPORT_DIR
    os.makedirs(output_dir, exist_ok=True)
    stamp = report.generated_at.strftime("%Y%m%d_%H%M%S")
    who = _sanitize(report.employee_id) if report.employee_id else "anonymous"
    path = os.path.join(output_dir, f"score_{who}_{stamp}_{report.submission_id[:8]}.json")
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(report.to_dict(), handle, indent=2, ensure_ascii=False)
    report.report_path = path
    return path


def format_report(report):
    """Return a human-readable text table of the report."""
    lines = [
        "=" * 72,
        "Score Report",
        "=" * 72,
        f"Employee ID : {report.employee_id or '-'}",
        f"Name        : {report.name or '-'}",
        f"Submission  : {report.submission_id}",
        f"Generated   : {report.generated_at.isoformat()}",
        "-" * 72,
        f"{'Module':<30}{'Tests':>8}{'Passed':>8}{'Pass Rate':>12}{'Score':>10}",
        "-" * 72,
    ]
    for m in report.modules:
        lines.append(
            f"{m.module_name:<30}{m.tests_run:>8}{m.passed:>8}"
            f"{m.pass_rate * 100:>11.2f}%{m.score:>10.2f}"
        )
    lines.append("-" * 72)
    lines.append(f"Total Score : {report.total_score:.2f} / 100")
    lines.append("=" * 72)
    return "\n".join(lines)


def run_scoring(employee_id=None, name=None, output_dir=None, save=True):
    """Run the full scoring pipeline and return the ScoreReport."""
    report = generate_report(employee_id=employee_id, name=name)
    if save:
        save_report(report, output_dir)
    return report


if __name__ == "__main__":
    result_report = run_scoring(save=True)
    print(format_report(result_report))
    if result_report.report_path:
        print(f"Report saved to: {result_report.report_path}")
