"""Local scoring script.

Runs the unit tests in the ``tests/`` directory, groups the results by
processing function, and produces per-module pass rates, module scores and a
total score. Results can be printed and optionally archived as JSON together
with the submitter's identity.
"""

from __future__ import annotations

import argparse
import json
import sys
import unittest
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterator, List, Optional, Sequence, Tuple

ROOT_DIR = Path(__file__).resolve().parent.parent
TESTS_DIR = ROOT_DIR / "tests"

if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

# (display name, function name used to match test ids)
MODULE_DEFINITIONS: List[Tuple[str, str]] = [
    ("Numeric Comparator", "compare_numbers"),
    ("Conditional Filter", "filter_data"),
    ("Dynamic Adder Generator", "create_adder"),
    ("Unique List Extractor", "extract_unique"),
    ("Recursive Replacer", "recursive_replace"),
    ("Batch Mapper & Replacer", "batch_map_replace"),
]


@dataclass
class ModuleScore:
    """Score of a single data processing module."""

    name: str
    function_name: str
    total_tests: int
    passed_tests: int
    pass_rate: float  # fraction in [0, 1]
    score: float  # percentage in [0, 100]

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "functionName": self.function_name,
            "totalTests": self.total_tests,
            "passedTests": self.passed_tests,
            "passRate": self.pass_rate,
            "score": self.score,
        }


@dataclass
class ScoreReport:
    """Complete scoring result for one run."""

    submission_id: str
    total_score: float
    pass_rate: float
    generated_at: str
    employee_id: Optional[str] = None
    user_name: Optional[str] = None
    modules: List[ModuleScore] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "submissionId": self.submission_id,
            "employeeId": self.employee_id,
            "name": self.user_name,
            "totalScore": self.total_score,
            "passRate": self.pass_rate,
            "generatedAt": self.generated_at,
            "modules": [module.to_dict() for module in self.modules],
        }


def _iter_cases(suite: unittest.TestSuite) -> Iterator[unittest.TestCase]:
    """Yield every test case contained in a (possibly nested) suite."""
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _iter_cases(item)
        else:
            yield item


def run_test_suite(tests_dir: Path = TESTS_DIR) -> Dict[str, bool]:
    """Discover and run the tests, returning a mapping of test id -> passed.

    Skipped and failed/erroring tests are recorded as not passed. A missing
    tests directory yields an empty mapping.
    """
    tests_dir = Path(tests_dir)
    if not tests_dir.is_dir():
        return {}

    loader = unittest.TestLoader()
    suite = loader.discover(
        start_dir=str(tests_dir),
        pattern="test*.py",
        top_level_dir=str(tests_dir),
    )
    outcome: Dict[str, bool] = {case.id(): True for case in _iter_cases(suite)}

    result = unittest.TestResult()
    suite.run(result)
    for case, _ in list(result.failures) + list(result.errors) + list(result.skipped):
        outcome[case.id()] = False
    return outcome


def compute_report(
    outcome: Dict[str, bool],
    employee_id: Optional[str] = None,
    user_name: Optional[str] = None,
) -> ScoreReport:
    """Build a ScoreReport from a test outcome mapping."""
    modules: List[ModuleScore] = []
    for display_name, function_name in MODULE_DEFINITIONS:
        matched = [passed for test_id, passed in outcome.items() if function_name in test_id]
        total = len(matched)
        passed_count = sum(1 for passed in matched if passed)
        rate = passed_count / total if total else 0.0
        modules.append(
            ModuleScore(
                name=display_name,
                function_name=function_name,
                total_tests=total,
                passed_tests=passed_count,
                pass_rate=round(rate, 4),
                score=round(rate * 100.0, 2),
            )
        )

    total_score = round(sum(m.score for m in modules) / len(modules), 2) if modules else 0.0
    all_total = len(outcome)
    all_passed = sum(1 for passed in outcome.values() if passed)
    overall_rate = round(all_passed / all_total, 4) if all_total else 0.0

    return ScoreReport(
        submission_id=uuid.uuid4().hex[:12],
        total_score=total_score,
        pass_rate=overall_rate,
        generated_at=datetime.now(timezone.utc).isoformat(),
        employee_id=employee_id,
        user_name=user_name,
        modules=modules,
    )


def evaluate(
    tests_dir: Path = TESTS_DIR,
    employee_id: Optional[str] = None,
    user_name: Optional[str] = None,
) -> ScoreReport:
    """Run the test suite and return the resulting ScoreReport."""
    outcome = run_test_suite(tests_dir)
    return compute_report(outcome, employee_id=employee_id, user_name=user_name)


def format_report(report: ScoreReport) -> str:
    """Render a ScoreReport as a human-readable text table."""
    lines = [
        "=" * 72,
        "Local Score Report",
        "=" * 72,
        f"Submission ID : {report.submission_id}",
        f"Employee ID   : {report.employee_id or '-'}",
        f"Name          : {report.user_name or '-'}",
        f"Generated At  : {report.generated_at}",
        "-" * 72,
        f"{'Module':<28}{'Passed/Total':>14}{'Pass Rate':>12}{'Score':>10}",
        "-" * 72,
    ]
    for module in report.modules:
        lines.append(
            f"{module.name:<28}"
            f"{f'{module.passed_tests}/{module.total_tests}':>14}"
            f"{module.pass_rate * 100:>11.2f}%"
            f"{module.score:>10.2f}"
        )
    lines.extend(
        [
            "-" * 72,
            f"Overall Pass Rate : {report.pass_rate * 100:.2f}%",
            f"TOTAL SCORE       : {report.total_score:.2f} / 100",
            "=" * 72,
        ]
    )
    return "\n".join(lines)


def write_report(report: ScoreReport, path: Path) -> Path:
    """Archive the report as JSON at ``path`` (parent directories are created)."""
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8") as handle:
        json.dump(report.to_dict(), handle, indent=2, ensure_ascii=False)
    return output


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run tests and produce a local score report.")
    parser.add_argument("--employee-id", dest="employee_id", default=None, help="Employee ID of the submitter")
    parser.add_argument("--name", dest="user_name", default=None, help="Name of the submitter")
    parser.add_argument("--output", dest="output", default=None, help="Path to archive the JSON report")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    report = evaluate(employee_id=args.employee_id, user_name=args.user_name)
    print(format_report(report))
    if args.output:
        path = write_report(report, Path(args.output))
        print(f"Report archived to: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
