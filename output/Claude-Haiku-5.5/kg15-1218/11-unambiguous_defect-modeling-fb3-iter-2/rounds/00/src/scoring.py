"""Score calculation and report formatting."""
from dataclasses import asdict
from datetime import datetime
from typing import Dict, List, Optional

from .models import Execution, ModuleScore, ScoreReport, TestResult

MAX_SCORE = 100.0


def build_score_report(
    module_results: Dict[str, List[TestResult]],
    execution: Optional[Execution] = None,
    now: Optional[datetime] = None,
) -> ScoreReport:
    """Compute per-module scores and the overall report.

    Each module score = module pass rate * 100. The total score is the
    equal-weight average of module scores. Overall pass rate is the ratio
    of passed tests to all tests.
    """
    module_scores: List[ModuleScore] = []
    total_tests = 0
    total_passed = 0
    for name in sorted(module_results):
        results = module_results[name]
        n = len(results)
        p = sum(1 for r in results if r.passed)
        rate = p / n if n else 0.0
        module_scores.append(
            ModuleScore(
                moduleName=name,
                totalTests=n,
                passedTests=p,
                passRate=round(rate, 4),
                score=round(rate * MAX_SCORE, 2),
            )
        )
        total_tests += n
        total_passed += p

    overall = total_passed / total_tests if total_tests else 0.0
    total_score = (
        round(sum(m.score for m in module_scores) / len(module_scores), 2)
        if module_scores
        else 0.0
    )
    return ScoreReport(
        overallPassRate=round(overall, 4),
        totalScore=total_score,
        generatedAt=now or datetime.now(),
        moduleScores=module_scores,
        execution=execution,
    )


def report_to_dict(report: ScoreReport) -> dict:
    """Convert a ScoreReport into a JSON-serializable dictionary."""
    execution = None
    if report.execution is not None:
        ex = report.execution
        execution = {
            "executionId": ex.executionId,
            "timestamp": ex.timestamp.isoformat(),
            "commandLine": ex.commandLine,
            "user": asdict(ex.user) if ex.user is not None else None,
        }
    return {
        "overallPassRate": report.overallPassRate,
        "totalScore": report.totalScore,
        "generatedAt": report.generatedAt.isoformat(),
        "moduleScores": [asdict(m) for m in report.moduleScores],
        "execution": execution,
    }


def format_report_text(report: ScoreReport) -> str:
    """Render a human-readable score report."""
    lines = ["=" * 60, "Score Report", "=" * 60]
    if report.execution is not None:
        ex = report.execution
        if ex.user is not None:
            lines.append(f"Employee ID : {ex.user.employeeId}")
            lines.append(f"Name        : {ex.user.name}")
        else:
            lines.append("Identity    : not specified")
        lines.append(f"Execution ID: {ex.executionId}")
        lines.append(f"Timestamp   : {ex.timestamp.isoformat(sep=' ', timespec='seconds')}")
        lines.append(f"Command     : {ex.commandLine}")
    lines.append(f"Generated at: {report.generatedAt.isoformat(sep=' ', timespec='seconds')}")
    lines.append("-" * 60)
    lines.append(f"{'Module':<20}{'Tests':>8}{'Passed':>8}{'PassRate':>12}{'Score':>10}")
    for m in report.moduleScores:
        lines.append(
            f"{m.moduleName:<20}{m.totalTests:>8}{m.passedTests:>8}"
            f"{m.passRate * 100:>11.2f}%{m.score:>10.2f}"
        )
    if not report.moduleScores:
        lines.append("No test modules found.")
    lines.append("-" * 60)
    lines.append(f"Overall pass rate: {report.overallPassRate * 100:.2f}%")
    lines.append(f"Total score     : {report.totalScore:.2f} / {MAX_SCORE:.0f}")
    lines.append("=" * 60)
    return "\n".join(lines)
