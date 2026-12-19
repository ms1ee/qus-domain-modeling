"""Test execution and local scoring.

Discovers unit tests in the tests/ directory, runs them, groups outcomes by
functional module (the test file name without the 'test_' prefix), and
computes pass rates and scores.
"""

import time
import traceback
import unittest
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, Iterator, List, Tuple

PASSED = "passed"
FAILED = "failed"
ERROR = "error"
SKIPPED = "skipped"

_RATE_Q = Decimal("0.0001")
_SCORE_Q = Decimal("0.01")


@dataclass
class TestOutcome:
    test_id: str
    module: str
    outcome: str
    duration_ms: int
    error_message: str = ""


@dataclass
class ModuleScore:
    module: str
    passed_count: int
    total_count: int
    pass_rate: Decimal
    score: Decimal


@dataclass
class ScoreReport:
    total_score: Decimal
    generated_at: str
    module_scores: List[ModuleScore] = field(default_factory=list)
    outcomes: List[TestOutcome] = field(default_factory=list)
    all_passed: bool = False

    def to_dict(self) -> dict:
        return {
            "total_score": str(self.total_score),
            "generated_at": self.generated_at,
            "all_passed": self.all_passed,
            "module_scores": [
                {
                    "module": m.module,
                    "passed_count": m.passed_count,
                    "total_count": m.total_count,
                    "pass_rate": str(m.pass_rate),
                    "score": str(m.score),
                }
                for m in self.module_scores
            ],
            "outcomes": [asdict(o) for o in self.outcomes],
        }


def discover_tests(tests_dir: str) -> unittest.TestSuite:
    """Discover all test_*.py unit tests under tests_dir."""
    loader = unittest.TestLoader()
    return loader.discover(start_dir=tests_dir, pattern="test*.py", top_level_dir=tests_dir)


def _flatten(suite: unittest.TestSuite) -> Iterator[unittest.TestCase]:
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _flatten(item)
        else:
            yield item


def _module_name(test: unittest.TestCase) -> str:
    raw = test.__class__.__module__.split(".")[-1]
    if raw.startswith("test_"):
        return raw[len("test_"):]
    return raw


def _short_error(result: unittest.TestResult) -> str:
    entries = result.errors + result.failures
    if not entries:
        return ""
    _, tb = entries[0]
    lines = [line for line in tb.strip().splitlines() if line.strip()]
    return lines[-1] if lines else ""


def run_tests(tests_dir: str) -> List[TestOutcome]:
    """Run all discovered tests and return one TestOutcome per test case."""
    suite = discover_tests(tests_dir)
    outcomes: List[TestOutcome] = []
    for test in _flatten(suite):
        result = unittest.TestResult()
        start = time.perf_counter()
        test.run(result)
        duration_ms = int(round((time.perf_counter() - start) * 1000))

        if result.errors:
            outcome = ERROR
        elif result.failures or result.unexpectedSuccesses:
            outcome = FAILED
        elif result.skipped:
            outcome = SKIPPED
        else:
            outcome = PASSED

        outcomes.append(
            TestOutcome(
                test_id=test.id(),
                module=_module_name(test),
                outcome=outcome,
                duration_ms=duration_ms,
                error_message=_short_error(result) if outcome in (FAILED, ERROR) else "",
            )
        )
    return outcomes


def compute_module_scores(outcomes: List[TestOutcome]) -> List[ModuleScore]:
    """Compute per-module pass rate and score (0-100)."""
    grouped: Dict[str, List[TestOutcome]] = {}
    for o in outcomes:
        grouped.setdefault(o.module, []).append(o)

    scores: List[ModuleScore] = []
    for module in sorted(grouped):
        items = grouped[module]
        total = len(items)
        passed = sum(1 for o in items if o.outcome == PASSED)
        rate = (Decimal(passed) / Decimal(total)).quantize(_RATE_Q, rounding=ROUND_HALF_UP)
        score = (rate * 100).quantize(_SCORE_Q, rounding=ROUND_HALF_UP)
        scores.append(ModuleScore(module, passed, total, rate, score))
    return scores


def compute_total_score(module_scores: List[ModuleScore]) -> Decimal:
    """Total score is the mean of module scores (0-100)."""
    if not module_scores:
        return Decimal("0.00")
    mean = sum(m.score for m in module_scores) / Decimal(len(module_scores))
    return mean.quantize(_SCORE_Q, rounding=ROUND_HALF_UP)


def build_report(outcomes: List[TestOutcome]) -> ScoreReport:
    """Build a full score report from test outcomes."""
    module_scores = compute_module_scores(outcomes)
    total = compute_total_score(module_scores)
    all_passed = bool(outcomes) and all(o.outcome == PASSED for o in outcomes)
    return ScoreReport(
        total_score=total,
        generated_at=datetime.now(timezone.utc).isoformat(),
        module_scores=module_scores,
        outcomes=outcomes,
        all_passed=all_passed,
    )


def format_report(report: ScoreReport) -> str:
    """Render a human-readable score report."""
    lines = []
    lines.append("=" * 64)
    lines.append("Module Score Report")
    lines.append("=" * 64)
    lines.append(f"{'Module':<20}{'Passed':>10}{'Pass Rate':>12}{'Score':>12}")
    lines.append("-" * 64)
    for m in report.module_scores:
        lines.append(
            f"{m.module:<20}{str(m.passed_count) + '/' + str(m.total_count):>10}"
            f"{str(m.pass_rate):>12}{str(m.score):>12}"
        )
    lines.append("-" * 64)
    lines.append(f"{'TOTAL SCORE':<42}{str(report.total_score):>22}")
    lines.append("=" * 64)

    failing = [o for o in report.outcomes if o.outcome in (FAILED, ERROR)]
    if failing:
        lines.append("Failed / errored tests:")
        for o in failing:
            lines.append(f"  [{o.outcome.upper()}] {o.test_id}")
            if o.error_message:
                lines.append(f"      {o.error_message}")
    else:
        lines.append("No failed or errored tests.")
    return "\n".join(lines)
