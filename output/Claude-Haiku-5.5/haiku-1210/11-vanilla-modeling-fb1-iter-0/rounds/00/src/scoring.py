"""Local scoring: runs per-module unit tests and computes scores.

Each functional module has a test file tests/test_<key>.py. Every module
receives an equal share of the 100-point total, multiplied by its pass rate.
"""

import dataclasses
import datetime as _dt
import importlib.util
import io
import json
import re
import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
TESTS_DIR = PROJECT_ROOT / "tests"
TOTAL_POINTS = 100.0

# (key, display name, interface function)
MODULES = [
    ("numeric_comparator", "Numeric Comparator", "compare_numbers"),
    ("conditional_filter", "Conditional Filter", "filter_data"),
    ("dynamic_adder", "Dynamic Adder Generator", "create_adder"),
    ("unique_extractor", "Unique List Extractor", "extract_unique"),
    ("recursive_replacer", "Recursive Replacer", "recursive_replace"),
    ("batch_mapper", "Batch Mapper & Replacer", "batch_map_replace"),
]


@dataclasses.dataclass
class Submission:
    employee_id: str = "anonymous"
    user_name: str = "anonymous"
    submitted_at: str = ""

    def __post_init__(self):
        if not self.submitted_at:
            self.submitted_at = _dt.datetime.now().isoformat(timespec="seconds")


@dataclasses.dataclass
class ModuleScore:
    key: str
    name: str
    test_file: str
    tests_run: int = 0
    passed: int = 0
    failed: int = 0
    pass_rate: float = 0.0
    weight: float = 0.0
    score: float = 0.0
    error: str = ""


@dataclasses.dataclass
class ScoreReport:
    total_score: float
    generated_at: str
    output_format: str
    employee_id: str
    user_name: str
    modules: list

    def to_dict(self):
        return {
            "employeeId": self.employee_id,
            "userName": self.user_name,
            "generatedAt": self.generated_at,
            "outputFormat": self.output_format,
            "totalScore": round(self.total_score, 2),
            "maxScore": TOTAL_POINTS,
            "modules": [
                {
                    "key": m.key,
                    "name": m.name,
                    "testFile": m.test_file,
                    "testsRun": m.tests_run,
                    "passed": m.passed,
                    "failed": m.failed,
                    "passRate": round(m.pass_rate, 4),
                    "weight": round(m.weight, 2),
                    "score": round(m.score, 2),
                    "error": m.error,
                }
                for m in self.modules
            ],
        }


def _ensure_import_path():
    root = str(PROJECT_ROOT)
    if root not in sys.path:
        sys.path.insert(0, root)


def _load_suite(test_file: Path):
    """Load a unittest suite from a single file. Returns (suite, error_message)."""
    module_name = "_scoring_tests_" + test_file.stem
    try:
        spec = importlib.util.spec_from_file_location(module_name, test_file)
        if spec is None or spec.loader is None:
            return None, "cannot create import spec"
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    except Exception as exc:  # import failure counts as failing module
        return None, f"import error: {exc!r}"
    loader = unittest.TestLoader()
    return loader.loadTestsFromModule(module), ""


def evaluate_module(key: str, name: str, weight: float) -> ModuleScore:
    """Run tests for one functional module and compute its score."""
    _ensure_import_path()
    test_file = TESTS_DIR / f"test_{key}.py"
    result = ModuleScore(key=key, name=name, test_file=str(test_file.relative_to(PROJECT_ROOT))
                         if test_file.is_absolute() and PROJECT_ROOT in test_file.parents
                         else str(test_file), weight=weight)
    if not test_file.exists():
        result.error = "test file missing"
        return result

    suite, err = _load_suite(test_file)
    if suite is None:
        result.error = err
        return result

    stream = io.StringIO()
    runner = unittest.TextTestRunner(stream=stream, verbosity=0)
    try:
        run = runner.run(suite)
    except Exception as exc:  # pragma: no cover - defensive
        result.error = f"runner error: {exc!r}"
        return result

    result.tests_run = run.testsRun
    result.failed = len(run.failures) + len(run.errors)
    result.passed = max(run.testsRun - result.failed, 0)
    result.pass_rate = (result.passed / result.tests_run) if result.tests_run else 0.0
    result.score = result.pass_rate * weight
    return result


def run_all_tests():
    """Run tests for every module and return a list of ModuleScore."""
    weight = TOTAL_POINTS / len(MODULES)
    return [evaluate_module(key, name, weight) for key, name, _ in MODULES]


def run_scoring(submission: Submission = None, output_format: str = "text") -> ScoreReport:
    """Compute the full score report for a submission."""
    if submission is None:
        submission = Submission()
    if output_format not in ("text", "json"):
        raise ValueError("output_format must be 'text' or 'json'")
    modules = run_all_tests()
    total = sum(m.score for m in modules)
    return ScoreReport(
        total_score=total,
        generated_at=_dt.datetime.now().isoformat(timespec="seconds"),
        output_format=output_format,
        employee_id=submission.employee_id,
        user_name=submission.user_name,
        modules=modules,
    )


def format_report(report: ScoreReport) -> str:
    """Format a report as text or JSON according to report.output_format."""
    if report.output_format == "json":
        return json.dumps(report.to_dict(), indent=2, ensure_ascii=False)
    lines = [
        "=" * 72,
        "Local Score Report",
        "=" * 72,
        f"Employee ID : {report.employee_id}",
        f"User Name   : {report.user_name}",
        f"Generated At: {report.generated_at}",
        "-" * 72,
        f"{'Module':<28}{'Passed/Total':>14}{'Pass Rate':>12}{'Score':>10}",
        "-" * 72,
    ]
    for m in report.modules:
        lines.append(
            f"{m.name:<28}{f'{m.passed}/{m.tests_run}':>14}"
            f"{m.pass_rate * 100:>11.1f}%{m.score:>10.2f}"
        )
        if m.error:
            lines.append(f"    ! {m.error}")
    lines.append("-" * 72)
    lines.append(f"Total Score : {report.total_score:.2f} / {TOTAL_POINTS:.0f}")
    lines.append("=" * 72)
    return "\n".join(lines)


def _safe_name(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]", "_", value) or "anonymous"


def save_report(report: ScoreReport, report_dir) -> Path:
    """Write the report to report_dir and return the file path."""
    report_dir = Path(report_dir)
    report_dir.mkdir(parents=True, exist_ok=True)
    stamp = _dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    ext = "json" if report.output_format == "json" else "txt"
    path = report_dir / f"score_{_safe_name(report.employee_id)}_{stamp}.{ext}"
    path.write_text(format_report(report) + "\n", encoding="utf-8")
    return path
