"""Local scoring script.

Runs the unit tests of every functional module, computes per-module pass
rates and scores, and produces an overall total score.
"""

import io
import json
import os
import sys
import unittest
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence

from src.platform_info import FUNCTIONAL_MODULES, FunctionalModule

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCORING_VERSION = "1.0.0"


@dataclass
class ModuleScore:
    module_key: str
    module_name: str
    total_tests: int
    passed_tests: int
    pass_rate: float
    score: float
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "moduleKey": self.module_key,
            "moduleName": self.module_name,
            "totalTests": self.total_tests,
            "passedTests": self.passed_tests,
            "passRate": self.pass_rate,
            "score": self.score,
            "error": self.error,
        }


@dataclass
class ScoreReport:
    total_score: float
    generated_at: datetime
    module_scores: List[ModuleScore] = field(default_factory=list)

    def all_passed(self) -> bool:
        return all(
            s.total_tests > 0 and s.passed_tests == s.total_tests and s.error is None
            for s in self.module_scores
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "totalScore": self.total_score,
            "generatedAt": self.generated_at.isoformat(),
            "moduleScores": [s.to_dict() for s in self.module_scores],
        }


def _summarize_traceback(text: str) -> str:
    lines = [line for line in text.strip().splitlines() if line.strip()]
    return lines[-1] if lines else "unknown error"


class ScoringScript:
    """Executes unit tests per module and computes scores.

    Each module's score is ``pass_rate * 100``; the total score is the
    equal-weighted average of all module scores, rounded to two decimals.
    """

    def __init__(
        self,
        project_root: str = PROJECT_ROOT,
        modules: Optional[Sequence[FunctionalModule]] = None,
        version: str = SCORING_VERSION,
    ) -> None:
        self.script_path = os.path.abspath(__file__)
        self.project_root = project_root
        self.version = version
        self.modules = list(modules) if modules is not None else list(FUNCTIONAL_MODULES)

    def _ensure_import_path(self) -> None:
        if self.project_root not in sys.path:
            sys.path.insert(0, self.project_root)

    def score_module(self, module: FunctionalModule) -> ModuleScore:
        self._ensure_import_path()
        suite = unittest.defaultTestLoader.loadTestsFromName(module.test_module)
        stream = io.StringIO()
        result = unittest.TextTestRunner(stream=stream, verbosity=0).run(suite)

        total = result.testsRun
        failed = len(result.failures) + len(result.errors) + len(result.skipped)
        passed = max(total - failed, 0)
        pass_rate = round(passed / total, 4) if total else 0.0

        error = None
        problems = list(result.errors) + list(result.failures)
        if problems:
            error = _summarize_traceback(problems[0][1])

        return ModuleScore(
            module_key=module.key,
            module_name=module.name,
            total_tests=total,
            passed_tests=passed,
            pass_rate=pass_rate,
            score=round(pass_rate * 100, 2),
            error=error,
        )

    def score_all(self) -> ScoreReport:
        scores = [self.score_module(module) for module in self.modules]
        total = round(sum(s.score for s in scores) / len(scores), 2) if scores else 0.0
        return ScoreReport(
            total_score=total,
            generated_at=datetime.now(timezone.utc),
            module_scores=scores,
        )

    def write_report(self, report: ScoreReport, path: str, extra: Optional[Dict[str, Any]] = None) -> str:
        payload: Dict[str, Any] = dict(extra or {})
        payload["report"] = report.to_dict()
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
        return os.path.abspath(path)


def format_report(report: ScoreReport) -> str:
    """Return a human-readable score table."""
    header = f"{'Module':<28}{'Tests':>7}{'Passed':>8}{'PassRate':>10}{'Score':>8}"
    lines = [header, "-" * len(header)]
    for s in report.module_scores:
        lines.append(
            f"{s.module_name:<28}{s.total_tests:>7}{s.passed_tests:>8}"
            f"{s.pass_rate * 100:>9.1f}%{s.score:>8.2f}"
        )
        if s.error:
            lines.append(f"    ! {s.error}")
    lines.append("-" * len(header))
    lines.append(f"Total score: {report.total_score:.2f} / 100")
    lines.append(f"Generated at: {report.generated_at.isoformat()}")
    return "\n".join(lines)


if __name__ == "__main__":
    from src.cli import main as cli_main

    sys.exit(cli_main(["score"]))
