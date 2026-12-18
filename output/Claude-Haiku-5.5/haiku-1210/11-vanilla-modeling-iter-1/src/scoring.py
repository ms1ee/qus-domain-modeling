"""Local score feedback and reporting.

Runs the unit tests of each functional module, computes per-module pass
rates, and produces a ScoreReport with detailed and total scores.
"""

import datetime
import io
import json
import os
import unittest
from dataclasses import dataclass, field
from typing import Dict, List, Optional

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")


@dataclass(frozen=True)
class FunctionalModule:
    """A functional module and the test file that verifies it."""
    module_name: str
    description: str
    test_file: str


MODULES: List[FunctionalModule] = [
    FunctionalModule("NumericComparator", "Universal numeric comparison (-1/0/1)",
                     "test_numeric_comparator.py"),
    FunctionalModule("ConditionalFilter", "Custom condition based data filter",
                     "test_conditional_filter.py"),
    FunctionalModule("DynamicAdderGenerator", "Dynamically generated adder functions",
                     "test_dynamic_adder_generator.py"),
    FunctionalModule("UniqueListExtractor", "Order-preserving unique extraction",
                     "test_unique_list_extractor.py"),
    FunctionalModule("RecursiveReplacer", "Recursive replacement in nested data",
                     "test_recursive_replacer.py"),
    FunctionalModule("BatchMapperReplacer", "Batch mapping and replacement",
                     "test_batch_mapper_replacer.py"),
]


@dataclass
class ModuleResult:
    module_name: str
    total: int = 0
    passed: int = 0
    failed: int = 0
    errors: List[str] = field(default_factory=list)

    @property
    def pass_rate(self) -> float:
        return (self.passed / self.total) if self.total else 0.0

    @property
    def score(self) -> float:
        return round(self.pass_rate * 100.0, 2)


@dataclass
class ScoreReport:
    total_score: float
    generated_at: datetime.datetime
    detailed_scores: Dict[str, float]
    employee_id: str = "anonymous"
    name: str = "anonymous"
    module_results: List[ModuleResult] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "employeeId": self.employee_id,
            "name": self.name,
            "totalScore": self.total_score,
            "generatedAt": self.generated_at.isoformat(timespec="seconds"),
            "detailedScores": dict(self.detailed_scores),
            "modules": [
                {
                    "moduleName": r.module_name,
                    "total": r.total,
                    "passed": r.passed,
                    "failed": r.failed,
                    "passRate": round(r.pass_rate, 4),
                    "score": r.score,
                    "errors": list(r.errors),
                }
                for r in self.module_results
            ],
        }


def _run_module_tests(module: FunctionalModule) -> ModuleResult:
    result = ModuleResult(module_name=module.module_name)
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=TESTS_DIR, pattern=module.test_file,
                            top_level_dir=TESTS_DIR)
    if suite.countTestCases() == 0:
        result.errors.append(f"no tests found in {module.test_file}")
        return result
    runner = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0)
    outcome = runner.run(suite)
    result.total = outcome.testsRun
    result.failed = len(outcome.failures) + len(outcome.errors)
    result.passed = result.total - result.failed
    for test, _tb in outcome.failures + outcome.errors:
        result.errors.append(str(test))
    return result


def evaluate(employee_id: str = "anonymous", name: str = "anonymous",
             modules: Optional[List[FunctionalModule]] = None) -> ScoreReport:
    """Run all module tests and build a ScoreReport."""
    modules = modules if modules is not None else MODULES
    results = [_run_module_tests(m) for m in modules]
    detailed = {r.module_name: r.score for r in results}
    total = round(sum(detailed.values()) / len(detailed), 2) if detailed else 0.0
    return ScoreReport(
        total_score=total,
        generated_at=datetime.datetime.now(),
        detailed_scores=detailed,
        employee_id=employee_id,
        name=name,
        module_results=results,
    )


def format_report(report: ScoreReport) -> str:
    """Return a human-readable text summary of a ScoreReport."""
    lines = [
        "=" * 60,
        "Score Report",
        "=" * 60,
        f"Employee ID : {report.employee_id}",
        f"Name        : {report.name}",
        f"Generated At: {report.generated_at.isoformat(timespec='seconds')}",
        "-" * 60,
        f"{'Module':<26}{'Passed/Total':>14}{'Pass Rate':>12}{'Score':>8}",
    ]
    for r in report.module_results:
        lines.append(f"{r.module_name:<26}{f'{r.passed}/{r.total}':>14}"
                     f"{r.pass_rate * 100:>11.2f}%{r.score:>8.2f}")
    lines.append("-" * 60)
    lines.append(f"Total Score : {report.total_score:.2f} / 100")
    lines.append("=" * 60)
    for r in report.module_results:
        for err in r.errors:
            lines.append(f"[{r.module_name}] {err}")
    return "\n".join(lines)


def write_report(report: ScoreReport, path: str) -> str:
    """Write the report as JSON to ``path`` (directories are created)."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(report.to_dict(), fh, indent=2, ensure_ascii=False)
    return path
