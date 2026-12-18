"""Local test execution, per-module scoring and report generation.

Scoring rules:
    * Every test module (tests/test_<module>.py) is a scored module.
    * Each module is worth an equal share of MAX_TOTAL_SCORE.
    * A module's score = its pass rate * its share.
    * Skipped and failed/erroneous tests count as not passed.
"""

import io
import json
import os
import re
import sys
import unittest
from dataclasses import asdict, dataclass, field
from datetime import datetime

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")
REPORTS_DIR = os.path.join(PROJECT_ROOT, "reports")
MAX_TOTAL_SCORE = 100.0


@dataclass
class ModuleScore:
    module: str
    total_tests: int
    passed_tests: int
    pass_rate: float
    score: float


@dataclass
class ScoreReport:
    generated_at: str
    employee_id: str
    name: str
    total_tests: int
    passed_tests: int
    overall_pass_rate: float
    total_score: float
    module_scores: list = field(default_factory=list)


def build_suite(tests_dir=TESTS_DIR, root=PROJECT_ROOT):
    """Discover unit tests under ``tests_dir``.

    The project root is put on sys.path so tests can import ``src``.
    """
    if root not in sys.path:
        sys.path.insert(0, root)
    if not os.path.isdir(tests_dir):
        return unittest.TestSuite()
    loader = unittest.TestLoader()
    return loader.discover(start_dir=tests_dir, pattern="test_*.py", top_level_dir=tests_dir)


def _iter_tests(suite):
    """Flatten a (possibly nested) test suite into individual test cases."""
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _iter_tests(item)
        elif item is not None:
            yield item


def _module_key(test_id):
    """Derive the module name (e.g. 'utils') from a test id such as
    'test_utils.TestCompare.test_basic'."""
    for part in test_id.split("."):
        if part.startswith("test_"):
            return part[len("test_"):]
    return "unknown"


def run_tests(tests_dir=TESTS_DIR, root=PROJECT_ROOT, verbosity=2):
    """Run all unit tests with verbose output. Returns True if all passed."""
    suite = build_suite(tests_dir, root)
    result = unittest.TextTestRunner(stream=sys.stdout, verbosity=verbosity).run(suite)
    return result.wasSuccessful()


def run_scores(employee_id="", name="", tests_dir=TESTS_DIR, root=PROJECT_ROOT):
    """Execute the tests and compute per-module and total scores.

    Returns a ScoreReport instance.
    """
    suite = build_suite(tests_dir, root)
    # Collect test objects before running: TestSuite.run may detach them.
    tests = list(_iter_tests(suite))

    runner = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0)
    result = runner.run(suite)

    failed_ids = {test.id() for test, _ in result.failures + result.errors}
    skipped_ids = {test.id() for test, _ in result.skipped}

    groups = {}
    for test in tests:
        test_id = test.id()
        key = _module_key(test_id)
        counts = groups.setdefault(key, [0, 0])
        counts[0] += 1
        if test_id not in failed_ids and test_id not in skipped_ids:
            counts[1] += 1

    module_count = len(groups)
    weight = MAX_TOTAL_SCORE / module_count if module_count else 0.0

    module_scores = []
    for key in sorted(groups):
        total, passed = groups[key]
        pass_rate = passed / total if total else 0.0
        module_scores.append(
            ModuleScore(
                module=key,
                total_tests=total,
                passed_tests=passed,
                pass_rate=round(pass_rate, 4),
                score=round(pass_rate * weight, 2),
            )
        )

    total_tests = sum(m.total_tests for m in module_scores)
    passed_tests = sum(m.passed_tests for m in module_scores)
    overall_rate = passed_tests / total_tests if total_tests else 0.0
    total_score = round(sum(m.score for m in module_scores), 2)

    return ScoreReport(
        generated_at=datetime.now().isoformat(timespec="seconds"),
        employee_id=employee_id or "",
        name=name or "",
        total_tests=total_tests,
        passed_tests=passed_tests,
        overall_pass_rate=round(overall_rate, 4),
        total_score=total_score,
        module_scores=module_scores,
    )


def format_report(report):
    """Return a human-readable text representation of a ScoreReport."""
    lines = [
        "=" * 60,
        "Local Score Report",
        "=" * 60,
        f"Generated at : {report.generated_at}",
        f"Employee ID  : {report.employee_id or '-'}",
        f"Name         : {report.name or '-'}",
        "-" * 60,
        f"{'Module':<20}{'Passed/Total':>14}{'Pass rate':>12}{'Score':>10}",
        "-" * 60,
    ]
    for m in report.module_scores:
        lines.append(
            f"{m.module:<20}{f'{m.passed_tests}/{m.total_tests}':>14}"
            f"{m.pass_rate * 100:>11.2f}%{m.score:>10.2f}"
        )
    if not report.module_scores:
        lines.append("(no test modules found)")
    lines.extend([
        "-" * 60,
        f"Overall pass rate : {report.overall_pass_rate * 100:.2f}%",
        f"Total score       : {report.total_score:.2f} / {MAX_TOTAL_SCORE:.0f}",
        "=" * 60,
    ])
    return "\n".join(lines)


def _sanitize(value):
    value = (value or "anonymous").strip()
    return re.sub(r"[^A-Za-z0-9_-]", "_", value) or "anonymous"


def save_report(report, reports_dir=REPORTS_DIR):
    """Persist the report as JSON and return the file path."""
    os.makedirs(reports_dir, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"score_{_sanitize(report.employee_id)}_{stamp}.json"
    path = os.path.join(reports_dir, filename)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(asdict(report), handle, indent=2, ensure_ascii=False)
    return path
