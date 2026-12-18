"""Local scoring: runs the unit tests and computes per-module pass rates and scores."""

import io
import sys
import unittest
from dataclasses import dataclass, asdict, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = PROJECT_ROOT / "src"
TESTS_DIR = PROJECT_ROOT / "tests"
TOTAL_POINTS = 100.0

# (module_id, display name, functions covered)
# Each module's unit tests live in tests/test_<module_id>.py
MODULE_SPECS: Tuple[Tuple[str, str, str], ...] = (
    ("numeric_comparator", "Numeric Comparator", "compare_numbers"),
    ("conditional_filter", "Conditional Filter", "filter_data"),
    ("dynamic_adder", "Dynamic Adder Generator", "create_adder"),
    ("unique_extractor", "Unique List Extractor", "extract_unique"),
    ("recursive_replacer", "Recursive Replacer", "recursive_replace"),
    ("batch_mapper", "Batch Mapper & Replacer", "batch_map_replace"),
)


@dataclass
class ModuleScore:
    module_id: str
    name: str
    functions: str
    total_tests: int
    passed_tests: int
    pass_rate: float
    score: float


@dataclass
class ScoreReport:
    total_score: float
    generated_at: str
    output_format: str
    tests_run: int
    tests_failed: int
    module_scores: List[ModuleScore] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def _ensure_import_paths() -> None:
    for path in (str(PROJECT_ROOT), str(SRC_DIR)):
        if path not in sys.path:
            sys.path.insert(0, path)


def _iter_cases(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _iter_cases(item)
        else:
            yield item


def _test_id(test) -> str:
    try:
        return test.id()
    except Exception:
        return repr(test)


def run_unit_tests() -> Tuple[unittest.TestResult, list]:
    """Discover and run all tests in tests/. Returns (result, test_cases)."""
    _ensure_import_paths()
    result = unittest.TestResult()
    if not TESTS_DIR.is_dir():
        return result, []
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=str(TESTS_DIR), pattern="test_*.py")
    cases = list(_iter_cases(suite))
    # Run quietly; detailed failures are gathered from the result object.
    runner = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0)
    runner.run(suite)
    return result, cases


def compute_module_scores(result: unittest.TestResult, cases: Sequence) -> List[ModuleScore]:
    """Compute per-module pass rates and weighted scores."""
    failed_ids = {_test_id(t) for t, _ in list(result.failures) + list(result.errors)}
    skipped_ids = {_test_id(t) for t, _ in result.skipped}

    counts: Dict[str, List[int]] = {}  # module name -> [total, passed]
    for case in cases:
        module_name = type(case).__module__.split(".")[-1]
        entry = counts.setdefault(module_name, [0, 0])
        entry[0] += 1
        case_id = _test_id(case)
        if case_id not in failed_ids and case_id not in skipped_ids:
            entry[1] += 1

    weight = TOTAL_POINTS / len(MODULE_SPECS)
    scores: List[ModuleScore] = []
    for module_id, display_name, functions in MODULE_SPECS:
        total, passed = counts.get(f"test_{module_id}", [0, 0])
        pass_rate = (passed / total) if total else 0.0
        scores.append(
            ModuleScore(
                module_id=module_id,
                name=display_name,
                functions=functions,
                total_tests=total,
                passed_tests=passed,
                pass_rate=round(pass_rate, 4),
                score=round(pass_rate * weight, 2),
            )
        )
    return scores


def build_score_report(output_format: str = "text") -> ScoreReport:
    """Run tests and build the score report."""
    result, cases = run_unit_tests()
    module_scores = compute_module_scores(result, cases)
    total = round(sum(m.score for m in module_scores), 2)
    failed = len(result.failures) + len(result.errors)
    return ScoreReport(
        total_score=total,
        generated_at=datetime.now(timezone.utc).isoformat(),
        output_format=output_format,
        tests_run=result.testsRun,
        tests_failed=failed,
        module_scores=module_scores,
    )


def render_text(report: ScoreReport) -> str:
    """Render the report as a human-readable table."""
    lines = [
        f"Score report generated at: {report.generated_at}",
        "",
        f"{'Module':<28}{'Tests':>7}{'Passed':>8}{'Pass Rate':>11}{'Score':>9}",
        "-" * 63,
    ]
    for m in report.module_scores:
        lines.append(
            f"{m.name:<28}{m.total_tests:>7}{m.passed_tests:>8}"
            f"{m.pass_rate * 100:>10.2f}%{m.score:>9.2f}"
        )
    lines.append("-" * 63)
    lines.append(f"Tests run: {report.tests_run}, failed/errored: {report.tests_failed}")
    lines.append(f"Total score: {report.total_score:.2f} / {TOTAL_POINTS:.0f}")
    return "\n".join(lines)
