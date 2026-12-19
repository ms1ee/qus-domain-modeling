"""Local scoring: runs unit test files and computes module pass rates and scores."""

import io
import json
import sys
import unittest
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_TESTS_DIR = PROJECT_ROOT / "tests"

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


@dataclass
class UserIdentity:
    employee_id: str
    name: str


@dataclass
class UnitTestCase:
    test_id: str
    scenario_type: str
    file_path: str
    passed: bool


@dataclass
class ModuleScore:
    module_name: str
    pass_rate: float
    score: float


@dataclass
class ScoreReport:
    total_score: float
    overall_pass_rate: float
    generated_at: str
    module_scores: List[ModuleScore] = field(default_factory=list)
    test_cases: List[UnitTestCase] = field(default_factory=list)
    submission_id: str = ""
    submitted_at: str = ""
    identity: Optional[UserIdentity] = None


def _scenario_type(test_id: str) -> str:
    """Infer scenario type (normal / abnormal / boundary) from the test id."""
    name = test_id.lower()
    if "boundary" in name or "edge" in name:
        return "boundary"
    if any(key in name for key in ("abnormal", "invalid", "error", "raise", "bad", "fail")):
        return "abnormal"
    return "normal"


def _flatten(suite):
    """Yield individual test cases from a (possibly nested) test suite."""
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _flatten(item)
        else:
            yield item


def _run_test_file(path: Path, tests_dir: Path):
    """Run a single test file and return (module_name, [UnitTestCase])."""
    loader = unittest.TestLoader()
    suite = loader.discover(
        start_dir=str(tests_dir),
        pattern=path.name,
        top_level_dir=str(tests_dir),
    )
    runner = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0)
    result = runner.run(suite)

    failed_ids = {case.id() for case, _ in result.failures + result.errors}
    skipped_ids = {case.id() for case, _ in result.skipped}

    module_name = path.stem[len("test_"):] if path.stem.startswith("test_") else path.stem
    cases: List[UnitTestCase] = []
    for case in _flatten(suite):
        test_id = case.id()
        passed = test_id not in failed_ids and test_id not in skipped_ids
        cases.append(
            UnitTestCase(
                test_id=test_id,
                scenario_type=_scenario_type(test_id),
                file_path=str(path),
                passed=passed,
            )
        )
    return module_name, cases


def run_scoring(tests_dir=None, identity: Optional[UserIdentity] = None) -> ScoreReport:
    """Run all test files in ``tests_dir`` and build a ScoreReport.

    Module score = module pass rate * 100. Total score = mean of module scores
    (modules without tests are ignored). Overall pass rate = passed / total tests.

    Raises:
        FileNotFoundError: if the tests directory does not exist.
    """
    tests_path = Path(tests_dir) if tests_dir is not None else DEFAULT_TESTS_DIR
    if not tests_path.is_dir():
        raise FileNotFoundError(f"tests directory not found: {tests_path}")

    module_scores: List[ModuleScore] = []
    all_cases: List[UnitTestCase] = []

    for path in sorted(tests_path.glob("test_*.py")):
        module_name, cases = _run_test_file(path, tests_path)
        if not cases:
            continue
        passed = sum(1 for c in cases if c.passed)
        pass_rate = passed / len(cases)
        module_scores.append(
            ModuleScore(module_name=module_name, pass_rate=pass_rate, score=pass_rate * 100.0)
        )
        all_cases.extend(cases)

    total_passed = sum(1 for c in all_cases if c.passed)
    overall_pass_rate = total_passed / len(all_cases) if all_cases else 0.0
    total_score = (
        sum(m.score for m in module_scores) / len(module_scores) if module_scores else 0.0
    )
    now = datetime.now(timezone.utc).isoformat()

    return ScoreReport(
        total_score=round(total_score, 2),
        overall_pass_rate=round(overall_pass_rate, 4),
        generated_at=now,
        module_scores=module_scores,
        test_cases=all_cases,
        submission_id=str(uuid.uuid4()),
        submitted_at=now,
        identity=identity,
    )


def format_report(report: ScoreReport) -> str:
    """Return a human-readable text summary of a ScoreReport."""
    lines = ["=" * 60, "Local Score Report", "=" * 60]
    if report.identity:
        lines.append(f"Employee ID : {report.identity.employee_id}")
        lines.append(f"Name        : {report.identity.name}")
    lines.append(f"Submission  : {report.submission_id}")
    lines.append(f"Generated at: {report.generated_at}")
    lines.append("-" * 60)
    lines.append(f"{'Module':<20}{'Tests':>8}{'Pass':>8}{'Pass Rate':>12}{'Score':>10}")
    for m in report.module_scores:
        cases = [c for c in report.test_cases if c.file_path.endswith(f"test_{m.module_name}.py")]
        total = len(cases)
        passed = sum(1 for c in cases if c.passed)
        lines.append(
            f"{m.module_name:<20}{total:>8}{passed:>8}{m.pass_rate * 100:>11.2f}%{m.score:>10.2f}"
        )
    lines.append("-" * 60)
    lines.append(f"Overall pass rate: {report.overall_pass_rate * 100:.2f}%")
    lines.append(f"Total score      : {report.total_score:.2f} / 100")
    lines.append("=" * 60)
    return "\n".join(lines)


def report_to_dict(report: ScoreReport) -> dict:
    """Convert a ScoreReport to a JSON-serializable dict."""
    return asdict(report)


def write_report(report: ScoreReport, output_path) -> Path:
    """Write the report as JSON to ``output_path`` and return the path."""
    path = Path(output_path)
    if path.parent and not path.parent.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(report_to_dict(report), fh, indent=2, ensure_ascii=False)
    return path
