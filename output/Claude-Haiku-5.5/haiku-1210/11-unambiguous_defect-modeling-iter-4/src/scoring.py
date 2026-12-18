"""Local scoring script.

Runs the unit tests of every functional module (one test file per module in
the project's ``tests/`` directory, named ``test_<module>.py``), computes the
pass rate per module, converts it to a score and aggregates a total score
out of 100.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import unittest
from dataclasses import dataclass, field
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

PROJECT_ROOT = Path(__file__).resolve().parent.parent
TESTS_DIR = PROJECT_ROOT / "tests"
SCRIPT_NAME = "local_scoring"
SCRIPT_VERSION = "1.0.0"
TOTAL_POSSIBLE = Decimal("100")

FUNCTIONAL_MODULES: Tuple[str, ...] = (
    "compare_numbers",
    "filter_data",
    "create_adder",
    "extract_unique",
    "recursive_replace",
    "batch_map_replace",
)

_RATE_Q = Decimal("0.0001")
_SCORE_Q = Decimal("0.01")


@dataclass
class UserIdentity:
    """Identity of the person submitting a run."""

    employee_id: Optional[str] = None
    name: Optional[str] = None

    def to_dict(self) -> Dict[str, Optional[str]]:
        return {"employeeId": self.employee_id, "name": self.name}


@dataclass
class ModuleScore:
    """Score of a single functional module."""

    module_name: str
    total_tests: int
    passed_tests: int
    pass_rate: Decimal
    score: Decimal

    def to_dict(self) -> Dict[str, object]:
        return {
            "moduleName": self.module_name,
            "totalTests": self.total_tests,
            "passedTests": self.passed_tests,
            "passRate": str(self.pass_rate),
            "score": str(self.score),
        }


@dataclass
class ScoreReport:
    """Aggregated score report."""

    total_score: Decimal
    generated_at: datetime
    module_scores: List[ModuleScore]
    identity: UserIdentity = field(default_factory=UserIdentity)

    def all_passed(self) -> bool:
        return all(
            m.total_tests > 0 and m.passed_tests == m.total_tests
            for m in self.module_scores
        )

    def to_dict(self) -> Dict[str, object]:
        return {
            "totalScore": str(self.total_score),
            "generatedAt": self.generated_at.isoformat(),
            "identity": self.identity.to_dict(),
            "modules": [m.to_dict() for m in self.module_scores],
        }


class ScoringScript:
    """Computes module pass rates and scores by running unit tests."""

    def __init__(
        self,
        tests_dir: Path = TESTS_DIR,
        modules: Sequence[str] = FUNCTIONAL_MODULES,
    ) -> None:
        if not modules:
            raise ValueError("at least one functional module is required")
        self.script_name = SCRIPT_NAME
        self.version = SCRIPT_VERSION
        self.tests_dir = Path(tests_dir)
        self.modules = tuple(modules)

    def test_file_for(self, module_name: str) -> Path:
        return self.tests_dir / f"test_{module_name}.py"

    def run_module_tests(self, module_name: str) -> Tuple[int, int]:
        """Run the tests of one module.

        Returns:
            (total_tests, passed_tests). A missing test file yields (0, 0).
            A test file that cannot be imported yields (1, 0).
        """
        path = self.test_file_for(module_name)
        if not path.is_file():
            return 0, 0

        sink = io.StringIO()
        try:
            with contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
                spec = importlib.util.spec_from_file_location(
                    f"_scored_{module_name}", path
                )
                if spec is None or spec.loader is None:
                    return 1, 0
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                suite = unittest.TestLoader().loadTestsFromModule(module)
                total = suite.countTestCases()
                runner = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0)
                result = runner.run(suite)
        except Exception:
            return 1, 0

        failed = len(result.failures) + len(result.errors) + len(result.skipped)
        passed = max(0, min(total, result.testsRun - failed))
        return total, passed

    def evaluate(self, identity: Optional[UserIdentity] = None) -> ScoreReport:
        """Run all module tests and compute the score report."""
        weight = TOTAL_POSSIBLE / Decimal(len(self.modules))
        module_scores: List[ModuleScore] = []
        for name in self.modules:
            total, passed = self.run_module_tests(name)
            if total:
                rate = (Decimal(passed) / Decimal(total)).quantize(
                    _RATE_Q, rounding=ROUND_HALF_UP
                )
            else:
                rate = Decimal("0").quantize(_RATE_Q)
            score = (rate * weight).quantize(_SCORE_Q, rounding=ROUND_HALF_UP)
            module_scores.append(
                ModuleScore(name, total, passed, rate, score)
            )
        total_score = sum(
            (m.score for m in module_scores), Decimal("0")
        ).quantize(_SCORE_Q, rounding=ROUND_HALF_UP)
        return ScoreReport(
            total_score=total_score,
            generated_at=datetime.now(),
            module_scores=module_scores,
            identity=identity or UserIdentity(),
        )


def format_report(report: ScoreReport) -> str:
    """Render a score report as human-readable text."""
    identity = report.identity
    lines = [
        "=" * 64,
        "Local Score Report",
        "=" * 64,
        f"Generated at : {report.generated_at.strftime('%Y-%m-%d %H:%M:%S')}",
        f"Employee ID  : {identity.employee_id or 'unspecified'}",
        f"Name         : {identity.name or 'unspecified'}",
        "-" * 64,
        f"{'Module':<22}{'Passed':>8}{'Total':>8}{'Pass Rate':>12}{'Score':>10}",
        "-" * 64,
    ]
    for m in report.module_scores:
        lines.append(
            f"{m.module_name:<22}{m.passed_tests:>8}{m.total_tests:>8}"
            f"{str(m.pass_rate):>12}{str(m.score):>10}"
        )
    lines.append("-" * 64)
    lines.append(f"TOTAL SCORE: {report.total_score} / {TOTAL_POSSIBLE}")
    lines.append("=" * 64)
    return "\n".join(lines)
