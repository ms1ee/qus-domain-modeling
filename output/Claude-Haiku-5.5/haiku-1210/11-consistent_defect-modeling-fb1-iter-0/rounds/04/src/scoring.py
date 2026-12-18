"""Local scoring: runs the unit tests and computes per-module scores.

Each functional module is scored with the same weight (100 points in total).
A module's pass rate is the fraction of its test cases that passed; its score
is pass_rate * weight. Test classes are mapped to modules through
``MODULE_TEST_CLASSES``.
"""

import json
import sys
import unittest
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent
TESTS_DIR = PROJECT_ROOT / "tests"

# (module name, test class name in tests/)
MODULE_TEST_CLASSES = [
    ("Numeric Comparator", "TestCompareNumbers"),
    ("Conditional Filter", "TestFilterData"),
    ("Dynamic Adder Generator", "TestCreateAdder"),
    ("Unique List Extractor", "TestExtractUnique"),
    ("Recursive Replacer", "TestRecursiveReplace"),
    ("Batch Mapper & Replacer", "TestBatchMapReplace"),
]

TOTAL_POINTS = 100.0


@dataclass
class ModuleScore:
    name: str
    passed: int
    total: int
    pass_rate: float
    score: float


@dataclass
class ScoreReport:
    module_scores: List[ModuleScore] = field(default_factory=list)
    total_score: float = 0.0
    generated_at: str = ""


def _ensure_import_path() -> None:
    root = str(PROJECT_ROOT)
    if root not in sys.path:
        sys.path.insert(0, root)


def _module_for_class(class_name: str) -> Optional[str]:
    for module_name, test_class in MODULE_TEST_CLASSES:
        if test_class == class_name:
            return module_name
    return None


def _iter_tests(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _iter_tests(item)
        else:
            yield item


def discover_tests() -> unittest.TestSuite:
    """Discover all test cases under the tests/ directory."""
    _ensure_import_path()
    if not TESTS_DIR.is_dir():
        return unittest.TestSuite()
    loader = unittest.TestLoader()
    return loader.discover(
        start_dir=str(TESTS_DIR),
        pattern="test*.py",
        top_level_dir=str(TESTS_DIR),
    )


def run_scoring() -> ScoreReport:
    """Run all tests silently and compute the score report."""
    suite = discover_tests()
    totals: Dict[str, int] = {name: 0 for name, _ in MODULE_TEST_CLASSES}
    failures: Dict[str, int] = {name: 0 for name, _ in MODULE_TEST_CLASSES}

    for test in _iter_tests(suite):
        module = _module_for_class(type(test).__name__)
        if module is not None:
            totals[module] += 1

    result = unittest.TestResult()
    suite.run(result)

    for test, _ in list(result.failures) + list(result.errors):
        module = _module_for_class(type(test).__name__)
        if module is not None:
            failures[module] += 1

    weight = TOTAL_POINTS / len(MODULE_TEST_CLASSES)
    module_scores: List[ModuleScore] = []
    for name, _ in MODULE_TEST_CLASSES:
        total = totals[name]
        passed = max(total - failures[name], 0)
        pass_rate = passed / total if total else 0.0
        module_scores.append(
            ModuleScore(
                name=name,
                passed=passed,
                total=total,
                pass_rate=round(pass_rate, 4),
                score=round(pass_rate * weight, 2),
            )
        )

    total_score = round(sum(m.score for m in module_scores), 2)
    return ScoreReport(
        module_scores=module_scores,
        total_score=total_score,
        generated_at=datetime.now().isoformat(timespec="seconds"),
    )


def format_report(report: ScoreReport) -> str:
    """Render the score report as a human-readable table."""
    lines = [
        "Score Report",
        f"Generated at: {report.generated_at}",
        "",
        f"{'Module':<28}{'Passed':>8}{'Total':>8}{'Pass Rate':>12}{'Score':>10}",
        "-" * 66,
    ]
    for m in report.module_scores:
        lines.append(
            f"{m.name:<28}{m.passed:>8}{m.total:>8}{m.pass_rate * 100:>11.2f}%{m.score:>10.2f}"
        )
    lines.append("-" * 66)
    lines.append(f"{'Total score':<28}{'':>8}{'':>8}{'':>12}{report.total_score:>10.2f}")
    return "\n".join(lines)


def write_json(payload: dict, path: str) -> None:
    """Write a JSON payload to ``path``, creating parent directories."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)
