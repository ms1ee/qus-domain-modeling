"""Local scoring script.

Runs the unit tests stored in the tests/ directory for every functional
module, computes per-module pass rates, and produces a ScoreReport with a
detailed score and a total score (0-100).

Only the Python standard library is used.
"""

import io
import json
import os
import sys
import unittest
from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Optional

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(PROJECT_ROOT, "src")
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")

# Functional modules evaluated by the scoring script. Each module M has its
# unit tests in tests/test_<M>.py.
MODULE_NAMES = [
    "compare_numbers",
    "filter_data",
    "create_adder",
    "extract_unique",
    "recursive_replace",
    "batch_map_replace",
]


@dataclass
class TestResult:
    """Outcome of a single unit test case."""

    test_id: str
    status: str  # PASS, FAIL, ERROR or SKIP
    executed_at: datetime
    error_message: str = ""

    def to_dict(self):
        return {
            "test_id": self.test_id,
            "status": self.status,
            "executed_at": self.executed_at.isoformat(),
            "error_message": self.error_message,
        }


@dataclass
class ModuleScore:
    """Pass statistics for one functional module."""

    module: str
    total: int
    passed: int
    pass_rate: float
    results: List[TestResult] = field(default_factory=list)
    note: str = ""

    def to_dict(self):
        return {
            "module": self.module,
            "total": self.total,
            "passed": self.passed,
            "pass_rate": self.pass_rate,
            "note": self.note,
            "results": [r.to_dict() for r in self.results],
        }


@dataclass
class ScoreReport:
    """Aggregated scoring report."""

    pass_rate: float
    detailed_score: str
    total_score: float
    generated_at: datetime
    modules: List[ModuleScore] = field(default_factory=list)

    def to_dict(self):
        return {
            "pass_rate": self.pass_rate,
            "detailed_score": self.detailed_score,
            "total_score": self.total_score,
            "generated_at": self.generated_at.isoformat(),
            "modules": [m.to_dict() for m in self.modules],
        }


class _RecordingResult(unittest.TestResult):
    """unittest result that records the outcome of every test case."""

    def __init__(self, stream=None, descriptions=None, verbosity=None):
        super().__init__(stream, descriptions, verbosity)
        self.records: List[TestResult] = []

    def _record(self, test, status, message=""):
        self.records.append(TestResult(test.id(), status, datetime.now(), message))

    def addSuccess(self, test):
        super().addSuccess(test)
        self._record(test, "PASS")

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self._record(test, "FAIL", self._exc_info_to_string(err, test))

    def addError(self, test, err):
        super().addError(test, err)
        self._record(test, "ERROR", self._exc_info_to_string(err, test))

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self._record(test, "SKIP", reason)


def ensure_import_paths():
    """Make src/ and the project root importable for the test modules."""
    for path in (SRC_DIR, PROJECT_ROOT):
        if path not in sys.path:
            sys.path.insert(0, path)


def _execute_suite(suite):
    result = _RecordingResult()
    suite.run(result)
    return result.records


def run_module_tests(module_name):
    """Run tests/test_<module_name>.py and return a ModuleScore."""
    test_file = os.path.join(TESTS_DIR, f"test_{module_name}.py")
    if not os.path.isfile(test_file):
        return ModuleScore(
            module=module_name,
            total=0,
            passed=0,
            pass_rate=0.0,
            results=[],
            note=f"test file not found: tests/test_{module_name}.py",
        )
    ensure_import_paths()
    loader = unittest.TestLoader()
    suite = loader.discover(
        start_dir=TESTS_DIR,
        pattern=f"test_{module_name}.py",
        top_level_dir=TESTS_DIR,
    )
    records = _execute_suite(suite)
    total = len(records)
    passed = sum(1 for r in records if r.status == "PASS")
    pass_rate = passed / total if total else 0.0
    note = "" if total else "no test cases discovered"
    return ModuleScore(module_name, total, passed, pass_rate, records, note)


def run_all_tests(verbosity=1):
    """Run every tests/test_*.py file with unittest output. Returns True if all passed."""
    if not os.path.isdir(TESTS_DIR):
        print(f"Test directory not found: {TESTS_DIR}")
        return False
    ensure_import_paths()
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=TESTS_DIR, pattern="test_*.py", top_level_dir=TESTS_DIR)
    runner = unittest.TextTestRunner(stream=sys.stdout, verbosity=verbosity)
    result = runner.run(suite)
    return result.wasSuccessful()


def build_report(module_scores):
    """Build a ScoreReport from a list of ModuleScore objects."""
    total = sum(m.total for m in module_scores)
    passed = sum(m.passed for m in module_scores)
    pass_rate = round(passed / total, 4) if total else 0.0
    if module_scores:
        mean_rate = sum(m.pass_rate for m in module_scores) / len(module_scores)
    else:
        mean_rate = 0.0
    total_score = round(mean_rate * 100, 2)

    lines = []
    for m in module_scores:
        line = f"{m.module}: {m.passed}/{m.total} passed ({m.pass_rate * 100:.2f}%)"
        if m.note:
            line += f" [{m.note}]"
        lines.append(line)
    lines.append(f"Total score: {total_score:.2f} / 100")

    return ScoreReport(
        pass_rate=pass_rate,
        detailed_score="\n".join(lines),
        total_score=total_score,
        generated_at=datetime.now(),
        modules=list(module_scores),
    )


class ScoringScript:
    """Local scoring script that evaluates the functional modules."""

    def __init__(self, name="local_scoring", script_path: Optional[str] = None):
        self.name = name
        self.script_path = script_path or os.path.abspath(__file__)

    def evaluate(self, module_names=None) -> ScoreReport:
        names = list(module_names) if module_names else list(MODULE_NAMES)
        module_scores = [run_module_tests(name) for name in names]
        return build_report(module_scores)


def write_report_json(report: ScoreReport, path: str, extra: Optional[dict] = None):
    """Write the report (optionally merged with extra data) as JSON."""
    payload = {"report": report.to_dict()}
    if extra:
        payload.update(extra)
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False, default=str)
    return path


def print_report(report: ScoreReport):
    """Print a human-readable score report."""
    print("=== Score Report ===")
    print(f"Generated at: {report.generated_at.isoformat(timespec='seconds')}")
    print(report.detailed_score)
    print(f"Overall pass rate: {report.pass_rate * 100:.2f}%")


if __name__ == "__main__":
    _report = ScoringScript().evaluate()
    print_report(_report)
    sys.exit(0 if _report.total_score == 100 else 1)
