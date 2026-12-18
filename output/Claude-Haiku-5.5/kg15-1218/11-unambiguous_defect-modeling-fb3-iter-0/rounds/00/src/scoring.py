"""Local scoring script.

Runs the unit tests in the `tests/` package for each data processing function,
computes per-module pass rates and scores, and produces an overall total score.

Convention: test methods for a function are named `test_<function_name>...`
inside `tests/test_utils.py`.
"""

import importlib
import sys
import unittest
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCRIPT_NAME = "scoring"
SCRIPT_PATH = str(Path(__file__).resolve())
TEST_PACKAGE = "tests"
TEST_MODULE = "test_utils"

# (function name, display name) for each data processing module.
PROCESSING_MODULES: List[Tuple[str, str]] = [
    ("compare_numbers", "Numeric Comparator"),
    ("filter_data", "Conditional Filter"),
    ("create_adder", "Dynamic Adder Generator"),
    ("extract_unique", "Unique List Extractor"),
    ("recursive_replace", "Recursive Replacer"),
    ("batch_map_replace", "Batch Mapper & Replacer"),
]


@dataclass
class ModuleScore:
    module_name: str
    display_name: str
    tests_total: int
    tests_passed: int
    pass_rate: float
    score: float
    failed_tests: List[str] = field(default_factory=list)


@dataclass
class ScoreReport:
    script_name: str
    script_path: str
    total_score: float
    generated_at: str
    module_scores: List[ModuleScore] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _iter_cases(suite):
    """Yield every TestCase contained (possibly nested) in a suite."""
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _iter_cases(item)
        else:
            yield item


def _load_test_module() -> Tuple[Optional[Any], Optional[str]]:
    if str(PROJECT_ROOT) not in sys.path:
        sys.path.insert(0, str(PROJECT_ROOT))
    module_name = f"{TEST_PACKAGE}.{TEST_MODULE}"
    try:
        return importlib.import_module(module_name), None
    except Exception as exc:  # broad: any failure to import tests is reported
        return None, f"could not import {module_name}: {exc}"


def _cases_for_function(module: Any, function_name: str) -> list:
    loader = unittest.TestLoader()
    suite = loader.loadTestsFromModule(module)
    prefix = f"test_{function_name}"
    return [
        case
        for case in _iter_cases(suite)
        if getattr(case, "_testMethodName", "").startswith(prefix)
    ]


def _score_cases(cases: list) -> Tuple[int, int, List[str]]:
    """Run cases and return (total, passed, failed test ids)."""
    total = len(cases)
    if total == 0:
        return 0, 0, []
    result = unittest.TestResult()
    unittest.TestSuite(cases).run(result)
    failed_ids = [case.id() for case, _ in result.failures]
    failed_ids += [case.id() for case, _ in result.errors]
    not_passed = len(result.failures) + len(result.errors) + len(result.skipped)
    passed = max(0, total - not_passed)
    return total, passed, failed_ids


def _module_score(
    function_name: str,
    display_name: str,
    module: Optional[Any],
) -> ModuleScore:
    if module is None:
        return ModuleScore(function_name, display_name, 0, 0, 0.0, 0.0, [])
    cases = _cases_for_function(module, function_name)
    total, passed, failed = _score_cases(cases)
    pass_rate = passed / total if total else 0.0
    return ModuleScore(
        module_name=function_name,
        display_name=display_name,
        tests_total=total,
        tests_passed=passed,
        pass_rate=round(pass_rate, 4),
        score=round(pass_rate * 100.0, 2),
        failed_tests=failed,
    )


def run_scoring() -> ScoreReport:
    """Run all module tests and build the score report.

    Each processing module contributes equally to the total score (0-100).
    """
    warnings: List[str] = []
    module, error = _load_test_module()
    if error:
        warnings.append(error)

    module_scores = [
        _module_score(name, display, module) for name, display in PROCESSING_MODULES
    ]
    if module_scores:
        total_score = sum(m.score for m in module_scores) / len(module_scores)
    else:
        total_score = 0.0

    return ScoreReport(
        script_name=SCRIPT_NAME,
        script_path=SCRIPT_PATH,
        total_score=round(total_score, 2),
        generated_at=datetime.now().isoformat(timespec="seconds"),
        module_scores=module_scores,
        warnings=warnings,
    )


def format_report(report: ScoreReport) -> str:
    """Render a score report as human-readable text."""
    lines = [
        "=" * 72,
        "Score Report",
        f"Generated at: {report.generated_at}",
        "=" * 72,
        f"{'Module':<28}{'Passed':>10}{'Pass Rate':>12}{'Score':>10}",
        "-" * 72,
    ]
    for m in report.module_scores:
        lines.append(
            f"{m.display_name:<28}"
            f"{str(m.tests_passed) + '/' + str(m.tests_total):>10}"
            f"{m.pass_rate * 100:>11.2f}%"
            f"{m.score:>10.2f}"
        )
    lines.append("-" * 72)
    lines.append(f"{'Total Score':<28}{'':>10}{'':>12}{report.total_score:>10.2f}")
    failed = [t for m in report.module_scores for t in m.failed_tests]
    if failed:
        lines.append("")
        lines.append("Failed tests:")
        lines.extend(f"  - {test_id}" for test_id in failed)
    if report.warnings:
        lines.append("")
        lines.append("Warnings:")
        lines.extend(f"  - {w}" for w in report.warnings)
    return "\n".join(lines)


if __name__ == "__main__":
    print(format_report(run_scoring()))
