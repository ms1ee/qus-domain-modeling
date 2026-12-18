"""Local scoring and reporting.

Discovers the unit tests in the project's tests/ directory, runs them,
computes per-module pass rates and an overall total score, and produces
a human-readable text report and a JSON archive.
"""

import json
import re
import sys
import unittest
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

SRC_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SRC_DIR.parent
TESTS_DIR = PROJECT_ROOT / "tests"
REPORT_DIR = PROJECT_ROOT / "reports"

PASSED = "passed"
FAILED = "failed"
ERROR = "error"
SKIPPED = "skipped"


def _module_name(test: unittest.TestCase) -> str:
    """Map a test case to its functional module name (test_utils -> utils)."""
    module = type(test).__module__
    if module.startswith("test_"):
        module = module[len("test_"):]
    return module


class _Recorder(unittest.TestResult):
    """TestResult that records the final outcome of every test case."""

    def __init__(self) -> None:
        super().__init__()
        # test id -> (module name, status)
        self.outcomes: Dict[str, tuple] = {}

    def _record(self, test: unittest.TestCase, status: str) -> None:
        self.outcomes[test.id()] = (_module_name(test), status)

    def addSuccess(self, test: unittest.TestCase) -> None:
        super().addSuccess(test)
        self._record(test, PASSED)

    def addFailure(self, test: unittest.TestCase, err: Any) -> None:
        super().addFailure(test, err)
        self._record(test, FAILED)

    def addError(self, test: unittest.TestCase, err: Any) -> None:
        super().addError(test, err)
        self._record(test, ERROR)

    def addSkip(self, test: unittest.TestCase, reason: str) -> None:
        super().addSkip(test, reason)
        self._record(test, SKIPPED)

    def addUnexpectedSuccess(self, test: unittest.TestCase) -> None:
        super().addUnexpectedSuccess(test)
        self._record(test, FAILED)

    def addSubTest(self, test: unittest.TestCase, subtest: Any, err: Any) -> None:
        super().addSubTest(test, subtest, err)
        if err is not None:
            self._record(test, FAILED)


def discover_tests() -> unittest.TestSuite:
    """Discover all test modules under tests/. Returns an empty suite if none exist."""
    if not TESTS_DIR.is_dir():
        return unittest.TestSuite()
    tests_dir = str(TESTS_DIR)
    if tests_dir not in sys.path:
        sys.path.insert(0, tests_dir)
    loader = unittest.TestLoader()
    return loader.discover(start_dir=tests_dir, pattern="test*.py", top_level_dir=tests_dir)


def run_tests(suite: Optional[unittest.TestSuite] = None) -> _Recorder:
    """Run the given suite (or discovered tests) and return the recorder."""
    if suite is None:
        suite = discover_tests()
    if SRC_DIR_STR not in sys.path:
        sys.path.insert(0, SRC_DIR_STR)
    recorder = _Recorder()
    suite.run(recorder)
    return recorder


SRC_DIR_STR = str(SRC_DIR)


def build_score_report(result: _Recorder, user_id: Optional[str] = None,
                       name: Optional[str] = None) -> Dict[str, Any]:
    """Compute per-module pass rates and the total score from recorded outcomes."""
    modules: Dict[str, Dict[str, Any]] = {}
    for test_id, (module, status) in sorted(result.outcomes.items()):
        entry = modules.setdefault(module, {"passed": 0, "total": 0, "failed_tests": []})
        entry["total"] += 1
        if status == PASSED:
            entry["passed"] += 1
        else:
            entry["failed_tests"].append({"test": test_id, "status": status})

    module_reports: Dict[str, Dict[str, Any]] = {}
    scores = []
    for module, entry in sorted(modules.items()):
        total = entry["total"]
        score = round(entry["passed"] / total * 100, 2) if total else 0.0
        scores.append(score)
        module_reports[module] = {
            "passed": entry["passed"],
            "total": total,
            "score": score,
            "failed_tests": entry["failed_tests"],
        }

    total_score = round(sum(scores) / len(scores), 2) if scores else 0.0
    all_passed = bool(result.outcomes) and all(
        status == PASSED for _, status in result.outcomes.values()
    )
    return {
        "user_id": user_id,
        "name": name,
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "tests_run": result.testsRun,
        "modules": module_reports,
        "total_score": total_score,
        "all_passed": all_passed,
    }


def format_report(report: Dict[str, Any]) -> str:
    """Render the score report as readable text."""
    lines = []
    lines.append("=" * 60)
    lines.append("Local Score Report")
    lines.append("=" * 60)
    lines.append(f"User ID   : {report.get('user_id') or '-'}")
    lines.append(f"Name      : {report.get('name') or '-'}")
    lines.append(f"Timestamp : {report['timestamp']}")
    lines.append(f"Tests run : {report['tests_run']}")
    lines.append("-" * 60)
    if not report["modules"]:
        lines.append("No tests were found.")
    else:
        lines.append(f"{'Module':<20}{'Passed':>10}{'Total':>10}{'Score':>12}")
        for module, info in report["modules"].items():
            lines.append(
                f"{module:<20}{info['passed']:>10}{info['total']:>10}{info['score']:>11.2f}%"
            )
        lines.append("-" * 60)
        for module, info in report["modules"].items():
            for failure in info["failed_tests"]:
                lines.append(f"  [{failure['status'].upper()}] {failure['test']}")
    lines.append("-" * 60)
    lines.append(f"TOTAL SCORE: {report['total_score']:.2f} / 100")
    lines.append("=" * 60)
    return "\n".join(lines)


def _safe_file_stem(user_id: Optional[str]) -> str:
    raw = user_id or "anonymous"
    return re.sub(r"[^A-Za-z0-9_.-]", "_", raw)


def write_report(report: Dict[str, Any], report_dir: Optional[Path] = None) -> Path:
    """Archive the report as JSON and return the file path."""
    directory = Path(report_dir) if report_dir else REPORT_DIR
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = directory / f"{_safe_file_stem(report.get('user_id'))}_{stamp}.json"
    with path.open("w", encoding="utf-8") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2)
    return path


def run_scoring(user_id: Optional[str] = None, name: Optional[str] = None,
                report_dir: Optional[Path] = None, write: bool = True) -> Dict[str, Any]:
    """Run all tests, compute the score report, and optionally archive it.

    Returns the report dictionary. If write is True, the path of the archived
    file is stored under the key 'report_path'.
    """
    result = run_tests()
    report = build_score_report(result, user_id=user_id, name=name)
    if write:
        report["report_path"] = str(write_report(report, report_dir))
    return report


if __name__ == "__main__":
    print(format_report(run_scoring()))
