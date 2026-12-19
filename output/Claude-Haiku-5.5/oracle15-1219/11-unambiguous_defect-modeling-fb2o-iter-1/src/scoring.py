"""Local scoring script.

Runs the unit tests in the tests/ directory, computes per-module pass rates and
scores, builds a ScoreReport and optionally saves it to disk.

Scoring rule: each functional module's score = pass rate * 100 (rounded to two
decimals). The total score is the arithmetic mean of the module scores, so a
total of 100 means every test passed.
"""

from __future__ import annotations

import contextlib
import datetime
import io
import json
import os
import re
import sys
import unittest
from dataclasses import dataclass, field

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")
DEFAULT_REPORT_DIR = os.path.join(PROJECT_ROOT, "reports")
SUPPORTED_FORMATS = ("text", "json")
FULL_SCORE = 100.0


@dataclass(frozen=True)
class ModuleSpec:
    """Describes one functional module and the test module that covers it."""

    key: str
    display_name: str
    function_name: str
    test_module: str


MODULE_SPECS = (
    ModuleSpec("numeric_comparator", "Numeric Comparator", "compare_numbers",
               "test_compare_numbers"),
    ModuleSpec("conditional_filter", "Conditional Filter", "filter_data",
               "test_filter_data"),
    ModuleSpec("dynamic_adder", "Dynamic Adder Generator", "create_adder",
               "test_create_adder"),
    ModuleSpec("unique_extractor", "Unique List Extractor", "extract_unique",
               "test_extract_unique"),
    ModuleSpec("recursive_replacer", "Recursive Replacer", "recursive_replace",
               "test_recursive_replace"),
    ModuleSpec("batch_mapper", "Batch Mapper & Replacer", "batch_map_replace",
               "test_batch_map_replace"),
)


@dataclass
class ModuleScore:
    """Score details for a single functional module."""

    key: str
    display_name: str
    function_name: str
    total_tests: int
    passed_tests: int
    pass_rate: float
    score: float

    def to_dict(self) -> dict:
        return {
            "key": self.key,
            "display_name": self.display_name,
            "function_name": self.function_name,
            "total_tests": self.total_tests,
            "passed_tests": self.passed_tests,
            "pass_rate": self.pass_rate,
            "score": self.score,
        }


@dataclass
class ScoreReport:
    """Aggregated scoring result."""

    total_score: float
    generated_at: str
    output_format: str
    employee_id: str | None = None
    name: str | None = None
    modules: list[ModuleScore] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "platform": _platform_label(),
            "employee_id": self.employee_id,
            "name": self.name,
            "generated_at": self.generated_at,
            "output_format": self.output_format,
            "total_score": self.total_score,
            "modules": [m.to_dict() for m in self.modules],
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, ensure_ascii=False)

    def to_text(self) -> str:
        header = "Score Report"
        lines = [
            header,
            "=" * len(header),
            f"Platform      : {_platform_label()}",
            f"Employee ID   : {self.employee_id or '-'}",
            f"Name          : {self.name or '-'}",
            f"Generated at  : {self.generated_at}",
            "",
            f"{'Module':<28}{'Function':<22}{'Passed/Total':>14}"
            f"{'Pass rate':>12}{'Score':>10}",
            "-" * 86,
        ]
        for m in self.modules:
            lines.append(
                f"{m.display_name:<28}{m.function_name:<22}"
                f"{f'{m.passed_tests}/{m.total_tests}':>14}"
                f"{m.pass_rate * 100:>11.2f}%{m.score:>10.2f}"
            )
        lines.append("-" * 86)
        lines.append(f"Total score: {self.total_score:.2f} / {FULL_SCORE:.0f}")
        return "\n".join(lines)

    def render(self, output_format: str) -> str:
        return self.to_json() if output_format == "json" else self.to_text()


def _platform_label() -> str:
    try:
        from src import PLATFORM_NAME, PLATFORM_VERSION
    except ImportError:  # pragma: no cover - fallback when imported oddly
        return "DataProcessingTestPlatform"
    return f"{PLATFORM_NAME} v{PLATFORM_VERSION}"


class _OutcomeRecorder(unittest.TestResult):
    """TestResult that records a pass/fail outcome per test id."""

    def __init__(self) -> None:
        super().__init__()
        self.outcomes: dict[str, bool] = {}

    def _record(self, test, passed: bool) -> None:
        test_id = test.id()
        self.outcomes[test_id] = self.outcomes.get(test_id, True) and passed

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

    def addExpectedFailure(self, test, err):
        super().addExpectedFailure(test, err)
        self._record(test, True)

    def addUnexpectedSuccess(self, test):
        super().addUnexpectedSuccess(test)
        self._record(test, False)

    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, err)
        if err is not None:
            self._record(test, False)


def _ensure_on_path(path: str) -> None:
    if path not in sys.path:
        sys.path.insert(0, path)


def run_unit_tests(tests_dir: str = TESTS_DIR) -> dict[str, bool]:
    """Discover and run unit tests; return a mapping of test id -> passed.

    Returns an empty dict if the tests directory does not exist.
    """
    if not os.path.isdir(tests_dir):
        return {}
    _ensure_on_path(PROJECT_ROOT)
    loader = unittest.TestLoader()
    suite = loader.discover(
        start_dir=tests_dir,
        pattern="test*.py",
        top_level_dir=tests_dir,
    )
    recorder = _OutcomeRecorder()
    with contextlib.redirect_stdout(io.StringIO()):
        suite.run(recorder)
    return dict(recorder.outcomes)


def _module_of(test_id: str) -> str:
    """Extract the test module name (first dotted component) from a test id."""
    return test_id.split(".")[0]


def compute_module_scores(outcomes: dict[str, bool]) -> list[ModuleScore]:
    """Compute per-module pass rates and scores from test outcomes."""
    scores: list[ModuleScore] = []
    for spec in MODULE_SPECS:
        results = [
            passed for test_id, passed in outcomes.items()
            if _module_of(test_id) == spec.test_module
        ]
        total = len(results)
        passed_count = sum(1 for r in results if r)
        pass_rate = passed_count / total if total else 0.0
        scores.append(
            ModuleScore(
                key=spec.key,
                display_name=spec.display_name,
                function_name=spec.function_name,
                total_tests=total,
                passed_tests=passed_count,
                pass_rate=round(pass_rate, 4),
                score=round(pass_rate * 100.0, 2),
            )
        )
    return scores


def compute_total_score(modules: list[ModuleScore]) -> float:
    """Mean of module scores, rounded to two decimals."""
    if not modules:
        return 0.0
    return round(sum(m.score for m in modules) / len(modules), 2)


def _normalize_identity(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


def generate_report(
    employee_id: str | None = None,
    name: str | None = None,
    tests_dir: str = TESTS_DIR,
    output_format: str = "text",
) -> ScoreReport:
    """Run the tests and build a ScoreReport.

    Raises:
        ValueError: if output_format is not supported.
    """
    if output_format not in SUPPORTED_FORMATS:
        raise ValueError(
            f"unsupported output format: {output_format!r} "
            f"(expected one of {SUPPORTED_FORMATS})"
        )
    outcomes = run_unit_tests(tests_dir)
    modules = compute_module_scores(outcomes)
    return ScoreReport(
        total_score=compute_total_score(modules),
        generated_at=datetime.datetime.now().isoformat(timespec="seconds"),
        output_format=output_format,
        employee_id=_normalize_identity(employee_id),
        name=_normalize_identity(name),
        modules=modules,
    )


def _safe_filename_part(text: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "_", text).strip("_")
    return cleaned or "anonymous"


def save_report(report: ScoreReport, output_dir: str = DEFAULT_REPORT_DIR) -> str:
    """Write the report to output_dir and return the file path."""
    os.makedirs(output_dir, exist_ok=True)
    stamp = report.generated_at.replace(":", "-")
    identity = _safe_filename_part(report.employee_id or "anonymous")
    extension = "json" if report.output_format == "json" else "txt"
    path = os.path.join(output_dir, f"score_{identity}_{stamp}.{extension}")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(report.render(report.output_format))
        fh.write("\n")
    return path
