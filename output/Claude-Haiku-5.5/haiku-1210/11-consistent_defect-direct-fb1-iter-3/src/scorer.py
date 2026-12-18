"""Local scoring: runs the unit tests in ``tests/`` and computes pass rates.

Each ``tests/test_<module>.py`` file is treated as one functional module.
Each module's score is its pass rate (0-100); the total score is the mean
of the module scores, so every module carries equal weight.
"""

import os
import re
import unittest
from dataclasses import dataclass, field
from datetime import datetime

TEST_FILE_RE = re.compile(r"^test_(.+)\.py$")


@dataclass
class ModuleScore:
    """Test statistics for a single module."""

    module: str
    total: int = 0
    passed: int = 0
    failed_tests: list = field(default_factory=list)

    @property
    def pass_rate(self):
        """Fraction of tests passed, between 0.0 and 1.0."""
        return self.passed / self.total if self.total else 0.0

    @property
    def score(self):
        """Module score on a 0-100 scale."""
        return round(self.pass_rate * 100, 2)


@dataclass
class ScoreReport:
    """Aggregated scoring result."""

    modules: list
    total_score: float
    generated_at: str


def _flatten(suite):
    """Yield individual test cases from a (possibly nested) suite."""
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _flatten(item)
        else:
            yield item


def _run_module(tests_dir, filename, module):
    """Run all tests in one test file and collect statistics."""
    loader = unittest.TestLoader()
    suite = loader.discover(
        start_dir=tests_dir, pattern=filename, top_level_dir=tests_dir
    )
    score = ModuleScore(module=module)
    for case in _flatten(suite):
        result = unittest.TestResult()
        case.run(result)
        score.total += 1
        if result.wasSuccessful() and not result.skipped:
            score.passed += 1
        else:
            score.failed_tests.append(case.id())
    return score


def run_scoring(tests_dir):
    """Run all module test files in ``tests_dir`` and return a ScoreReport."""
    modules = []
    if os.path.isdir(tests_dir):
        for filename in sorted(os.listdir(tests_dir)):
            match = TEST_FILE_RE.match(filename)
            if not match:
                continue
            modules.append(_run_module(tests_dir, filename, match.group(1)))

    if modules:
        total_score = round(sum(m.score for m in modules) / len(modules), 2)
    else:
        total_score = 0.0

    return ScoreReport(
        modules=modules,
        total_score=total_score,
        generated_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    )


def format_report(report, name=None, identity=None):
    """Return a human-readable text report."""
    lines = ["=" * 60, "Local Score Report", "=" * 60]
    if identity:
        lines.append(f"Identity : {identity}")
    if name:
        lines.append(f"Name     : {name}")
    lines.append(f"Generated: {report.generated_at}")
    lines.append("-" * 60)
    if not report.modules:
        lines.append("No test modules found.")
    for module in report.modules:
        lines.append(
            f"Module {module.module:<20} passed {module.passed}/{module.total}"
            f"  pass rate {module.pass_rate * 100:6.2f}%  score {module.score:6.2f}"
        )
        for test_id in module.failed_tests:
            lines.append(f"    FAILED: {test_id}")
    lines.append("-" * 60)
    lines.append(f"TOTAL SCORE: {report.total_score:.2f} / 100")
    lines.append("=" * 60)
    return "\n".join(lines)
