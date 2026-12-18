"""Local scoring: runs the unit tests in tests/ and computes module scores.

Each functional module contributes an equal share of TOTAL_SCORE. The module
score equals the module's test pass rate multiplied by its share.
"""

import datetime
import io
import json
import os
import sys
import unittest
from dataclasses import asdict, dataclass
from typing import List, Optional, Sequence, Tuple

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(SRC_DIR)
TESTS_DIR = os.path.join(ROOT_DIR, "tests")

MODULES = (
    "compare_numbers",
    "filter_data",
    "create_adder",
    "extract_unique",
    "recursive_replace",
    "batch_map_replace",
)
TOTAL_SCORE = 100.0


@dataclass
class ModuleScore:
    module: str
    total_tests: int
    passed_tests: int
    pass_rate: float
    score: float


@dataclass
class ScoreReport:
    total_score: float
    generated_at: str
    employee_id: Optional[str]
    name: Optional[str]
    module_scores: List[ModuleScore]


def _ensure_import_paths():
    """Make both the project root (src.*) and src/ (bare utils) importable."""
    for path in (ROOT_DIR, SRC_DIR):
        if path not in sys.path:
            sys.path.insert(0, path)


def discover_tests():
    """Discover unit tests in the tests/ directory."""
    if not os.path.isdir(TESTS_DIR):
        return unittest.TestSuite()
    _ensure_import_paths()
    loader = unittest.TestLoader()
    return loader.discover(start_dir=TESTS_DIR, top_level_dir=TESTS_DIR)


def _iter_test_cases(suite):
    """Flatten a (possibly nested) test suite into a list of test cases."""
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _iter_test_cases(item)
        else:
            yield item


def execute_tests(verbosity: int = 0, stream=None) -> Tuple[list, unittest.TestResult]:
    """Run all discovered tests.

    Returns (test_cases, result). The test case list is captured before running
    because unittest may detach executed tests from their suites.
    """
    suite = discover_tests()
    tests = list(_iter_test_cases(suite))
    runner = unittest.TextTestRunner(
        stream=stream if stream is not None else io.StringIO(),
        verbosity=verbosity,
    )
    result = runner.run(suite)
    return tests, result


def _base_id(test) -> str:
    """Return the test id without any subtest parameter suffix."""
    return test.id().split(" ")[0]


def module_for_test(test) -> Optional[str]:
    """Map a test case to a functional module using its dotted id.

    The first id segment containing a module name (e.g. test_compare_numbers)
    determines the module.
    """
    for part in test.id().split("."):
        for module in MODULES:
            if module in part:
                return module
    return None


def compute_module_scores(tests: Sequence, result: unittest.TestResult) -> List[ModuleScore]:
    """Compute per-module pass rates and scores from a test run."""
    failed_ids = {_base_id(t) for t, _ in result.failures + result.errors}
    skipped_ids = {_base_id(t) for t, _ in result.skipped}

    counts = {module: [0, 0] for module in MODULES}  # [total, passed]
    for test in tests:
        module = module_for_test(test)
        if module is None:
            continue
        counts[module][0] += 1
        tid = _base_id(test)
        if tid not in failed_ids and tid not in skipped_ids:
            counts[module][1] += 1

    weight = TOTAL_SCORE / len(MODULES)
    scores = []
    for module in MODULES:
        total, passed = counts[module]
        pass_rate = (passed / total) if total else 0.0
        scores.append(
            ModuleScore(
                module=module,
                total_tests=total,
                passed_tests=passed,
                pass_rate=round(pass_rate, 4),
                score=round(pass_rate * weight, 2),
            )
        )
    return scores


def build_report(
    tests: Sequence,
    result: unittest.TestResult,
    employee_id: Optional[str] = None,
    name: Optional[str] = None,
) -> ScoreReport:
    """Build a ScoreReport from a completed test run."""
    module_scores = compute_module_scores(tests, result)
    total = round(sum(ms.score for ms in module_scores), 2)
    return ScoreReport(
        total_score=total,
        generated_at=datetime.datetime.now().isoformat(timespec="seconds"),
        employee_id=employee_id,
        name=name,
        module_scores=module_scores,
    )


def format_report(report: ScoreReport) -> str:
    """Render a ScoreReport as human-readable text."""
    line = "=" * 64
    lines = [
        line,
        "Local Score Report",
        line,
        f"Employee ID  : {report.employee_id or 'N/A'}",
        f"Name         : {report.name or 'N/A'}",
        f"Generated at : {report.generated_at}",
        "-" * 64,
        f"{'Module':<22}{'Tests':>8}{'Passed':>8}{'PassRate':>10}{'Score':>10}",
        "-" * 64,
    ]
    for ms in report.module_scores:
        lines.append(
            f"{ms.module:<22}{ms.total_tests:>8}{ms.passed_tests:>8}"
            f"{ms.pass_rate * 100:>9.1f}%{ms.score:>10.2f}"
        )
    lines.append("-" * 64)
    lines.append(f"Total score  : {report.total_score:.2f} / {TOTAL_SCORE:.0f}")
    lines.append(line)
    return "\n".join(lines)


def save_report(report: ScoreReport, path: str) -> str:
    """Write the report as JSON to path (parent directories are created)."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(asdict(report), handle, indent=2, ensure_ascii=False)
    return path
