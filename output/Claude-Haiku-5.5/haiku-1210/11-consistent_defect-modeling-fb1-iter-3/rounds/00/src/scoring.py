"""Local scoring script.

Runs the unit tests in the ``tests/`` directory, computes the pass rate of
each functional module, converts pass rates to scores and produces a
total score.
"""

import datetime as _dt
import io
import os
import sys
import unittest
from dataclasses import dataclass, field
from typing import Iterator, List, Optional, Tuple

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(PROJECT_ROOT, "src")
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")
RESULTS_DIR = os.path.join(PROJECT_ROOT, "results")

# (display name, key used in test file name tests/test_<key>.py)
MODULE_SPECS = (
    ("NumericComparator", "numeric_comparator"),
    ("ConditionalFilter", "conditional_filter"),
    ("DynamicAdderGenerator", "dynamic_adder_generator"),
    ("UniqueListExtractor", "unique_list_extractor"),
    ("RecursiveReplacer", "recursive_replacer"),
    ("BatchMapperReplacer", "batch_mapper_replacer"),
)


@dataclass
class TestOutcome:
    testId: str
    moduleName: str
    passed: bool


@dataclass
class ModuleScore:
    moduleName: str
    totalTests: int
    passedTests: int
    passRate: float
    score: float


@dataclass
class ScoreReport:
    totalScore: float
    generatedAt: str
    moduleScores: List[ModuleScore] = field(default_factory=list)


def _ensure_import_paths() -> None:
    for path in (PROJECT_ROOT, SRC_DIR):
        if path not in sys.path:
            sys.path.insert(0, path)


def _load_suite() -> unittest.TestSuite:
    if not os.path.isdir(TESTS_DIR):
        raise FileNotFoundError(f"tests directory not found: {TESTS_DIR}")
    _ensure_import_paths()
    loader = unittest.TestLoader()
    return loader.discover(start_dir=TESTS_DIR, pattern="test*.py", top_level_dir=TESTS_DIR)


def run_suite(stream=None, verbosity: int = 1) -> Tuple[unittest.TestSuite, unittest.TestResult]:
    """Discover and run all tests. Returns the suite and the result."""
    suite = _load_suite()
    out = stream if stream is not None else sys.stdout
    runner = unittest.TextTestRunner(stream=out, verbosity=verbosity)
    result = runner.run(suite)
    return suite, result


def _iter_cases(suite) -> Iterator[unittest.TestCase]:
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _iter_cases(item)
        else:
            yield item


def _module_key(case: unittest.TestCase) -> Optional[str]:
    module = type(case).__module__.split(".")[-1]
    if module.startswith("test_"):
        module = module[len("test_"):]
    valid = {key for _, key in MODULE_SPECS}
    return module if module in valid else None


def evaluate(stream=None, verbosity: int = 0) -> Tuple[ScoreReport, unittest.TestResult]:
    """Run the tests and build a ScoreReport.

    Each module's pass rate is passed/total; its score is pass rate * 100.
    The total score is the average of the module scores.
    """
    out = stream if stream is not None else io.StringIO()
    suite, result = run_suite(out, verbosity)

    failed_ids = {t.id() for t, _ in list(result.failures) + list(result.errors)}
    skipped_ids = {t.id() for t, _ in result.skipped}

    outcomes: List[TestOutcome] = []
    for case in _iter_cases(suite):
        key = _module_key(case)
        if key is None:
            continue
        passed = case.id() not in failed_ids and case.id() not in skipped_ids
        outcomes.append(TestOutcome(case.id(), key, passed))

    module_scores: List[ModuleScore] = []
    for display_name, key in MODULE_SPECS:
        mine = [o for o in outcomes if o.moduleName == key]
        total = len(mine)
        passed_count = sum(1 for o in mine if o.passed)
        rate = passed_count / total if total else 0.0
        module_scores.append(
            ModuleScore(
                moduleName=display_name,
                totalTests=total,
                passedTests=passed_count,
                passRate=round(rate, 4),
                score=round(rate * 100, 2),
            )
        )

    total_score = round(sum(m.score for m in module_scores) / len(module_scores), 2)
    report = ScoreReport(
        totalScore=total_score,
        generatedAt=_dt.datetime.now().isoformat(timespec="seconds"),
        moduleScores=module_scores,
    )
    return report, result


def format_report(report: ScoreReport) -> str:
    """Render a ScoreReport as a human-readable table."""
    header = f"{'Module':<24}{'Passed':>8}{'Total':>8}{'Pass Rate':>12}{'Score':>10}"
    lines = [
        "=" * len(header),
        "Local Score Report",
        f"Generated at: {report.generatedAt}",
        "=" * len(header),
        header,
        "-" * len(header),
    ]
    for m in report.moduleScores:
        lines.append(
            f"{m.moduleName:<24}{m.passedTests:>8}{m.totalTests:>8}"
            f"{m.passRate * 100:>11.2f}%{m.score:>10.2f}"
        )
    lines.append("-" * len(header))
    lines.append(f"{'Total Score':<24}{'':>8}{'':>8}{'':>12}{report.totalScore:>10.2f}")
    lines.append("=" * len(header))
    return "\n".join(lines)
