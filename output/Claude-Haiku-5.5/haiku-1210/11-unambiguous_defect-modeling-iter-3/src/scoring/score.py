"""Local scoring script.

Runs the unit tests in the `tests/` directory, computes per-module pass rates
and scores, produces a ScoreReport, and optionally archives it as a JSON
submission together with the user's identity.

Usage:
    python src/scoring/score.py --employee-id E001 --name "Alice"
"""

import argparse
import datetime as _dt
import json
import os
import re
import sys
import unittest
from dataclasses import asdict, dataclass, field
from typing import Dict, List, Optional, Tuple

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")
SUBMISSIONS_DIR = os.path.join(PROJECT_ROOT, "submissions")

if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from dataplatform.registry import build_platform  # noqa: E402


@dataclass
class UnitTestCase:
    name: str
    scenarioType: str
    passed: bool


@dataclass
class ModuleScore:
    moduleName: str
    passRate: float
    score: float
    totalCases: int
    passedCases: int
    cases: List[UnitTestCase] = field(default_factory=list)


@dataclass
class ScoreReport:
    totalScore: float
    generatedAt: _dt.datetime
    moduleScores: List[ModuleScore] = field(default_factory=list)
    identity: Dict[str, str] = field(default_factory=dict)


def make_identity(employee_id: Optional[str] = None, name: Optional[str] = None) -> Dict[str, str]:
    """Build a user identity dict. Returns {} when neither value is given.

    Raises:
        ValueError: if only one of the two values is given or either is empty.
    """
    if employee_id is None and name is None:
        return {}
    employee_id = "" if employee_id is None else str(employee_id).strip()
    name = "" if name is None else str(name).strip()
    if not employee_id or not name:
        raise ValueError("both --employee-id and --name must be provided and non-empty")
    return {"employeeId": employee_id, "name": name}


def infer_scenario(test_method_name: str) -> str:
    """Infer the scenario type (normal / abnormal / boundary) from a test name."""
    lowered = test_method_name.lower()
    if "boundary" in lowered or "edge" in lowered:
        return "boundary"
    if any(key in lowered for key in ("invalid", "error", "raise", "abnormal", "bad", "type")):
        return "abnormal"
    return "normal"


class _RecordingResult(unittest.TestResult):
    """TestResult that records pass/fail outcome for every test."""

    def __init__(self):
        super().__init__()
        self.outcomes: List[Tuple[str, bool]] = []

    def _record(self, test, passed: bool) -> None:
        self.outcomes.append((test.id(), passed))

    def addSuccess(self, test):
        super().addSuccess(test)
        self._record(test, True)

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self._record(test, False)

    def addError(self, test, err):
        super().addError(test, err)
        self._record(test, False)

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self._record(test, False)


def build_suite() -> unittest.TestSuite:
    """Discover all unit tests under the tests/ directory."""
    if not os.path.isdir(TESTS_DIR):
        return unittest.TestSuite()
    loader = unittest.TestLoader()
    return loader.discover(start_dir=TESTS_DIR, pattern="test_*.py", top_level_dir=TESTS_DIR)


def run_suite(suite: unittest.TestSuite) -> List[Tuple[str, bool]]:
    """Run a suite silently and return (test_id, passed) outcomes."""
    result = _RecordingResult()
    suite.run(result)
    return result.outcomes


def _split_test_id(test_id: str) -> Tuple[str, str]:
    """Map a test id to (module name, case name).

    Test modules are named `test_<module>`, so `test_utils` maps to `utils`.
    Import failures appear as unittest._FailedTest and are mapped the same way.
    """
    parts = test_id.split(".")
    if parts[0] == "unittest":
        raw = parts[-1]
        case_name = f"{raw} (import failed)"
    else:
        raw = parts[0]
        case_name = ".".join(parts[1:]) or raw
    module = raw[len("test_"):] if raw.startswith("test_") else raw
    return module, case_name


def compute_module_scores(module_names: List[str], outcomes: List[Tuple[str, bool]]) -> List[ModuleScore]:
    """Compute pass rate and score (0-100) for each registered module."""
    buckets: Dict[str, List[UnitTestCase]] = {name: [] for name in module_names}
    for test_id, passed in outcomes:
        module, case_name = _split_test_id(test_id)
        if module in buckets:
            scenario = infer_scenario(case_name.rsplit(".", 1)[-1])
            buckets[module].append(UnitTestCase(case_name, scenario, passed))

    scores: List[ModuleScore] = []
    for name in module_names:
        cases = buckets[name]
        total = len(cases)
        passed = sum(1 for c in cases if c.passed)
        rate = passed / total if total else 0.0
        scores.append(
            ModuleScore(
                moduleName=name,
                passRate=round(rate, 4),
                score=round(rate * 100, 2),
                totalCases=total,
                passedCases=passed,
                cases=cases,
            )
        )
    return scores


class ScoringScript:
    """Runs the local scoring process and produces a ScoreReport."""

    def __init__(self, name: str = "local_score", script_path: Optional[str] = None):
        self.name = name
        self.scriptPath = script_path or os.path.abspath(__file__)

    def run(self, identity: Optional[Dict[str, str]] = None) -> ScoreReport:
        platform = build_platform()
        module_names = [m.name for m in platform.modules]
        outcomes = run_suite(build_suite())
        scores = compute_module_scores(module_names, outcomes)
        total = round(sum(s.score for s in scores) / len(scores), 2) if scores else 0.0
        return ScoreReport(
            totalScore=total,
            generatedAt=_dt.datetime.now(),
            moduleScores=scores,
            identity=dict(identity or {}),
        )


def report_to_dict(report: ScoreReport) -> dict:
    return {
        "totalScore": report.totalScore,
        "generatedAt": report.generatedAt.isoformat(timespec="seconds"),
        "identity": report.identity,
        "moduleScores": [asdict(s) for s in report.moduleScores],
    }


def format_report(report: ScoreReport) -> str:
    """Render a ScoreReport as a human-readable text table."""
    lines = [
        "=" * 64,
        "Local Score Report",
        f"Generated at: {report.generatedAt.isoformat(timespec='seconds')}",
    ]
    if report.identity:
        lines.append(f"Employee ID : {report.identity.get('employeeId', '')}")
        lines.append(f"Name        : {report.identity.get('name', '')}")
    lines.append("-" * 64)
    lines.append(f"{'Module':<20}{'Cases':>8}{'Passed':>8}{'PassRate':>12}{'Score':>10}")
    for s in report.moduleScores:
        lines.append(
            f"{s.moduleName:<20}{s.totalCases:>8}{s.passedCases:>8}"
            f"{s.passRate * 100:>11.2f}%{s.score:>10.2f}"
        )
        for case in s.cases:
            status = "PASS" if case.passed else "FAIL"
            lines.append(f"    [{status}] [{case.scenarioType}] {case.name}")
    lines.append("-" * 64)
    lines.append(f"Total score: {report.totalScore:.2f} / 100")
    lines.append("=" * 64)
    return "\n".join(lines)


def archive_report(report: ScoreReport, out_dir: str = SUBMISSIONS_DIR) -> str:
    """Write the report as a JSON submission archive and return its absolute path."""
    os.makedirs(out_dir, exist_ok=True)
    employee_id = report.identity.get("employeeId") or "anonymous"
    safe_id = re.sub(r"[^A-Za-z0-9_-]+", "_", employee_id)
    stamp = report.generatedAt.strftime("%Y%m%d_%H%M%S")
    path = os.path.join(out_dir, f"{safe_id}_{stamp}.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(report_to_dict(report), fh, ensure_ascii=False, indent=2)
    return os.path.abspath(path)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Run local tests and compute the score.")
    parser.add_argument("--employee-id", help="Employee ID of the submitter")
    parser.add_argument("--name", help="Name of the submitter")
    parser.add_argument("--no-archive", action="store_true", help="Do not archive the report")
    args = parser.parse_args(argv)

    try:
        identity = make_identity(args.employee_id, args.name)
    except ValueError as exc:
        parser.error(str(exc))

    report = ScoringScript().run(identity)
    print(format_report(report))
    if not args.no_archive:
        print(f"Archived to: {archive_report(report)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
