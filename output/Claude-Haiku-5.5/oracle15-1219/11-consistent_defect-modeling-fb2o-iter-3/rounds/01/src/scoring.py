"""Local test execution and score feedback.

Discovers unit tests under the project's tests/ directory, groups results by
module (test_<module>.py -> <module>), computes pass rates and scores, and
writes JSON reports.
"""

import io
import json
import os
import sys
import unittest
from datetime import datetime

from models import ExecutionRun, ModuleScore, ScoreReport, UserIdentity

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")
REPORTS_DIR = os.path.join(PROJECT_ROOT, "reports")
EXPECTED_MODULES = ("utils",)
TEST_FILE_PATTERN = "test_*.py"
TEST_PREFIX = "test_"

_FailedTest = getattr(unittest.loader, "_FailedTest", None)


def ensure_import_paths() -> None:
    """Make src/ and the project root importable for test modules."""
    for path in (SRC_DIR, PROJECT_ROOT):
        if path not in sys.path:
            sys.path.insert(0, path)


def discover_suite(tests_dir: str = TESTS_DIR):
    """Discover unit tests. Returns None if the tests directory does not exist."""
    if not os.path.isdir(tests_dir):
        return None
    ensure_import_paths()
    loader = unittest.TestLoader()
    return loader.discover(
        start_dir=tests_dir,
        pattern=TEST_FILE_PATTERN,
        top_level_dir=tests_dir,
    )


def flatten_tests(suite) -> list:
    """Return the individual test cases contained in a (possibly nested) suite."""
    if suite is None:
        return []
    cases = []
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            cases.extend(flatten_tests(item))
        else:
            cases.append(item)
    return cases


def _module_of(test) -> str:
    """Map a test case to the module name derived from its test file."""
    if _FailedTest is not None and isinstance(test, _FailedTest):
        name = test._testMethodName
    else:
        name = test.id().split(".")[0]
    if name.startswith(TEST_PREFIX):
        name = name[len(TEST_PREFIX):]
    return name or "unknown"


def run_suite(suite, verbosity: int = 0, stream=None):
    """Run a suite and return the unittest result (None if there is no suite)."""
    if suite is None:
        return None
    runner = unittest.TextTestRunner(
        stream=stream if stream is not None else io.StringIO(),
        verbosity=verbosity,
    )
    return runner.run(suite)


def summarize_results(cases: list, result) -> dict:
    """Return a mapping module -> (passed, total)."""
    not_passed_ids = set()
    if result is not None:
        for test, _ in list(result.failures) + list(result.errors) + list(result.skipped):
            not_passed_ids.add(test.id())

    summary = {}
    for case in cases:
        module = _module_of(case)
        passed, total = summary.get(module, (0, 0))
        ok = case.id() not in not_passed_ids
        summary[module] = (passed + int(ok), total + 1)
    return summary


def build_module_scores(summary: dict) -> list:
    """Build ModuleScore entries for expected and discovered modules."""
    scores = []
    for module in sorted(set(EXPECTED_MODULES) | set(summary)):
        passed, total = summary.get(module, (0, 0))
        rate = passed / total if total else 0.0
        scores.append(
            ModuleScore(
                module_name=module,
                passed=passed,
                total=total,
                pass_rate=round(rate, 4),
                score=round(rate * 100, 2),
            )
        )
    return scores


def evaluate(tests_dir: str = TESTS_DIR, verbosity: int = 0, stream=None,
             identity: UserIdentity = None):
    """Run the tests and compute the score report.

    Returns a tuple (ScoreReport, unittest result or None).
    """
    suite = discover_suite(tests_dir)
    cases = flatten_tests(suite)
    result = run_suite(suite, verbosity=verbosity, stream=stream)
    summary = summarize_results(cases, result)
    module_scores = build_module_scores(summary)

    total_tests = sum(s.total for s in module_scores)
    total_passed = sum(s.passed for s in module_scores)
    overall_rate = total_passed / total_tests if total_tests else 0.0
    total_score = (
        sum(s.score for s in module_scores) / len(module_scores) if module_scores else 0.0
    )

    report = ScoreReport(
        total_score=round(total_score, 2),
        overall_pass_rate=round(overall_rate, 4),
        generated_at=datetime.now(),
        module_scores=module_scores,
        identity=identity if identity is not None else UserIdentity(),
    )
    return report, result


def is_successful(result) -> bool:
    """True if tests were executed and all of them passed."""
    return result is not None and result.testsRun > 0 and result.wasSuccessful()


def format_report(report: ScoreReport) -> str:
    """Render a human-readable score report."""
    lines = [
        "=" * 60,
        "Local Score Report",
        "=" * 60,
        f"Employee ID : {report.identity.employee_id or '-'}",
        f"Name        : {report.identity.name or '-'}",
        f"Generated at: {report.generated_at.isoformat(timespec='seconds')}",
        "-" * 60,
        f"{'Module':<20}{'Passed/Total':>15}{'Pass Rate':>13}{'Score':>12}",
        "-" * 60,
    ]
    for s in report.module_scores:
        lines.append(
            f"{s.module_name:<20}{f'{s.passed}/{s.total}':>15}"
            f"{s.pass_rate * 100:>12.2f}%{s.score:>12.2f}"
        )
    lines.extend([
        "-" * 60,
        f"Overall pass rate: {report.overall_pass_rate * 100:.2f}%",
        f"Total score      : {report.total_score:.2f} / 100",
        "=" * 60,
    ])
    return "\n".join(lines)


def write_report(report: ScoreReport, run: ExecutionRun, reports_dir: str = REPORTS_DIR) -> str:
    """Write the execution record and score report as JSON. Returns the file path."""
    os.makedirs(reports_dir, exist_ok=True)
    stamp = run.timestamp.strftime("%Y%m%d_%H%M%S")
    path = os.path.join(reports_dir, f"score_report_{stamp}_{run.run_id[:8]}.json")
    payload = {"execution": run.to_dict(), "report": report.to_dict()}
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)
    return path
