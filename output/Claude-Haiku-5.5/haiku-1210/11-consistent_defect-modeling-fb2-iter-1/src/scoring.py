"""Local scoring: runs unit tests, computes module pass rates and scores, renders reports."""

import datetime as dt
import inspect
import json
import os
import sys
import unittest
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")
OUTPUT_FORMATS = ("text", "json")

# Functional modules and their descriptions (DataProcessingModule).
MODULES: Dict[str, str] = {
    "utils": "Data processing functions (src/utils.py)",
}


@dataclass
class UserIdentity:
    employee_id: str = "anonymous"
    name: str = "anonymous"

    @property
    def marker(self) -> str:
        return f"{self.employee_id}:{self.name}"


@dataclass
class UnitTestResult:
    name: str
    module: str
    scenario_type: str
    passed: bool
    file_path: str


@dataclass
class ModuleScore:
    module: str
    description: str
    total_tests: int
    passed_tests: int
    pass_rate: float
    score: float


@dataclass
class ScoreReport:
    total_score: float
    generated_at: str
    output_format: str
    employee_id: str
    name: str
    identity_marker: str
    module_scores: List[ModuleScore] = field(default_factory=list)
    test_results: List[UnitTestResult] = field(default_factory=list)

    @property
    def all_passed(self) -> bool:
        return bool(self.test_results) and all(r.passed for r in self.test_results)

    def to_dict(self) -> dict:
        return {
            "totalScore": self.total_score,
            "generatedAt": self.generated_at,
            "outputFormat": self.output_format,
            "employeeId": self.employee_id,
            "name": self.name,
            "identityMarker": self.identity_marker,
            "moduleScores": [asdict(m) for m in self.module_scores],
            "testResults": [asdict(t) for t in self.test_results],
        }


class _RecordingResult(unittest.TestResult):
    """TestResult that records (test, passed) pairs in execution order."""

    def __init__(self):
        super().__init__()
        self.records = []

    def addSuccess(self, test):
        super().addSuccess(test)
        self.records.append((test, True))

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self.records.append((test, False))

    def addError(self, test, err):
        super().addError(test, err)
        self.records.append((test, False))

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self.records.append((test, False))

    def addExpectedFailure(self, test, err):
        super().addExpectedFailure(test, err)
        self.records.append((test, True))

    def addUnexpectedSuccess(self, test):
        super().addUnexpectedSuccess(test)
        self.records.append((test, False))


def _scenario_type(method_name: str) -> str:
    name = method_name.lower()
    if any(k in name for k in ("boundary", "edge", "limit", "empty")):
        return "boundary"
    if any(k in name for k in ("error", "invalid", "abnormal", "raise", "wrong", "bad")):
        return "abnormal"
    return "normal"


def _module_key(test) -> str:
    """Map a test case to a module key, e.g. test_utils -> utils."""
    cls = type(test)
    if cls.__name__ == "_FailedTest":  # import failure of a test module
        module_name = getattr(test, "_testMethodName", "") or ""
    else:
        module_name = cls.__module__ or ""
    base = module_name.split(".")[-1]
    if base.startswith("test_"):
        base = base[len("test_"):]
    return base


def _test_file(test) -> str:
    try:
        return inspect.getfile(type(test))
    except (TypeError, OSError):
        return ""


def run_unit_tests(tests_dir: str = DEFAULT_TESTS_DIR,
                   project_root: str = PROJECT_ROOT) -> List[UnitTestResult]:
    """Discover and run all unit tests under tests_dir, returning per-test results."""
    if not os.path.isdir(tests_dir):
        return []
    for path in (project_root, os.path.join(project_root, "src")):
        if path not in sys.path:
            sys.path.insert(0, path)

    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=tests_dir, pattern="test*.py", top_level_dir=tests_dir)
    result = _RecordingResult()
    suite.run(result)

    results: List[UnitTestResult] = []
    for test, passed in result.records:
        method = getattr(test, "_testMethodName", "") or test.id()
        results.append(
            UnitTestResult(
                name=test.id(),
                module=_module_key(test),
                scenario_type=_scenario_type(method),
                passed=passed,
                file_path=_test_file(test),
            )
        )
    return results


def compute_module_scores(results: List[UnitTestResult]) -> List[ModuleScore]:
    """Compute pass rate and score (0-100) for every declared module and any discovered module."""
    groups: Dict[str, List[UnitTestResult]] = {m: [] for m in MODULES}
    for r in results:
        groups.setdefault(r.module, []).append(r)

    scores: List[ModuleScore] = []
    for key, items in groups.items():
        total = len(items)
        passed = sum(1 for i in items if i.passed)
        rate = passed / total if total else 0.0
        scores.append(
            ModuleScore(
                module=key,
                description=MODULES.get(key, "Undeclared module"),
                total_tests=total,
                passed_tests=passed,
                pass_rate=round(rate, 4),
                score=round(rate * 100.0, 2),
            )
        )
    return scores


def build_report(results: List[UnitTestResult], identity: UserIdentity,
                 output_format: str = "text",
                 now: Optional[dt.datetime] = None) -> ScoreReport:
    """Build a ScoreReport; total score is the equal-weight average of module scores."""
    if output_format not in OUTPUT_FORMATS:
        raise ValueError(f"unsupported output format: {output_format}")
    module_scores = compute_module_scores(results)
    total = (
        round(sum(m.score for m in module_scores) / len(module_scores), 2)
        if module_scores else 0.0
    )
    stamp = (now or dt.datetime.now()).isoformat(timespec="seconds")
    return ScoreReport(
        total_score=total,
        generated_at=stamp,
        output_format=output_format,
        employee_id=identity.employee_id,
        name=identity.name,
        identity_marker=identity.marker,
        module_scores=module_scores,
        test_results=list(results),
    )


def render_text(report: ScoreReport) -> str:
    lines = [
        "=" * 60,
        "Score Report",
        "=" * 60,
        f"Generated at : {report.generated_at}",
        f"Employee ID  : {report.employee_id}",
        f"Name         : {report.name}",
        "",
        f"{'Module':<12}{'Tests':>8}{'Passed':>8}{'PassRate':>10}{'Score':>10}",
        "-" * 48,
    ]
    for m in report.module_scores:
        lines.append(
            f"{m.module:<12}{m.total_tests:>8}{m.passed_tests:>8}"
            f"{m.pass_rate * 100:>9.2f}%{m.score:>10.2f}"
        )
    lines.append("-" * 48)
    lines.append("")
    lines.append("Unit test details:")
    if not report.test_results:
        lines.append("  (no tests found)")
    for r in report.test_results:
        status = "PASS" if r.passed else "FAIL"
        lines.append(f"  [{status}] [{r.scenario_type}] {r.name}")
    lines.append("")
    lines.append(f"Total Score: {report.total_score:.2f} / 100")
    return "\n".join(lines)


def render_json(report: ScoreReport) -> str:
    return json.dumps(report.to_dict(), indent=2, ensure_ascii=False)


def render_report(report: ScoreReport, output_format: str) -> str:
    if output_format == "json":
        return render_json(report)
    return render_text(report)


def run_scoring(tests_dir: str = DEFAULT_TESTS_DIR,
                identity: Optional[UserIdentity] = None,
                output_format: str = "text",
                output_path: Optional[str] = None) -> ScoreReport:
    """Run tests, build the report and optionally write it to output_path."""
    identity = identity or UserIdentity()
    results = run_unit_tests(tests_dir)
    report = build_report(results, identity, output_format)
    if output_path:
        directory = os.path.dirname(os.path.abspath(output_path))
        os.makedirs(directory, exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as fh:
            fh.write(render_report(report, output_format) + "\n")
    return report
