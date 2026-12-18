"""Local scoring script.

Discovers the unit tests in the ``tests/`` directory, runs them, groups the
results by functional module, and produces LocalScoreReport records with
pass rates and scores. The total score is the sum of module scores, where
each module carries an equal share of TOTAL_SCORE.
"""

import inspect
import io
import json
import os
import re
import sys
import unittest
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Dict, List, Optional, TextIO

PROJECT_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir)
)
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")
TOTAL_SCORE = 100.0
TEST_FILE_PREFIX = "test_"
_FAILED_IMPORT_CLASS_MODULE = "unittest.loader"


@dataclass
class UnitTestCaseResult:
    """Outcome of a single unit test case (UnitTestCase in the domain model)."""

    test_id: str
    name: str
    scenario_type: str
    file_path: str
    passed: bool
    module_name: str

    def to_dict(self) -> dict:
        return {
            "testId": self.test_id,
            "name": self.name,
            "scenarioType": self.scenario_type,
            "filePath": self.file_path,
            "passed": self.passed,
            "moduleName": self.module_name,
        }


@dataclass
class LocalScoreReport:
    """Score for one functional module (LocalScoreReport in the domain model)."""

    report_id: str
    module_name: str
    pass_rate: float
    score: float
    total_score: float
    generated_at: str

    def to_dict(self) -> dict:
        return asdict(self)


def _flatten_suite(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _flatten_suite(item)
        else:
            yield item


def _module_name_from_stem(stem: str) -> str:
    stem = stem.split(".")[-1]
    if stem.startswith(TEST_FILE_PREFIX):
        stem = stem[len(TEST_FILE_PREFIX):]
    return stem


def _scenario_type(test_name: str) -> str:
    lowered = test_name.lower()
    if "boundary" in lowered or "edge" in lowered:
        return "boundary"
    if any(
        keyword in lowered
        for keyword in ("error", "invalid", "raise", "abnormal", "exception", "bad", "wrong")
    ):
        return "abnormal"
    return "normal"


def _ensure_import_path(path: str) -> None:
    for entry in (PROJECT_ROOT, path):
        if entry not in sys.path:
            sys.path.insert(0, entry)


def discover_tests(tests_dir: str = TESTS_DIR) -> unittest.TestSuite:
    """Discover all test_*.py modules in *tests_dir*.

    Raises:
        FileNotFoundError: if *tests_dir* does not exist.
    """
    if not os.path.isdir(tests_dir):
        raise FileNotFoundError(f"tests directory not found: {tests_dir}")
    _ensure_import_path(tests_dir)
    loader = unittest.TestLoader()
    return loader.discover(
        start_dir=tests_dir, pattern="test*.py", top_level_dir=tests_dir
    )


def _relative_path(path: str) -> str:
    try:
        return os.path.relpath(path, PROJECT_ROOT).replace(os.sep, "/")
    except ValueError:
        return path


def run_unit_tests(tests_dir: str = TESTS_DIR) -> List[UnitTestCaseResult]:
    """Run all discovered unit tests and return one result per test case."""
    suite = discover_tests(tests_dir)
    runner = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0)
    run_result = runner.run(suite)
    passed_ids = {test.id() for test in run_result.successes}

    results: List[UnitTestCaseResult] = []
    for test in _flatten_suite(suite):
        cls = test.__class__
        test_id = test.id()
        method_name = getattr(test, "_testMethodName", test_id.split(".")[-1])
        if cls.__module__ == _FAILED_IMPORT_CLASS_MODULE:
            # Import failure: _testMethodName holds the name of the module.
            module_name = _module_name_from_stem(method_name)
            file_path = os.path.join(tests_dir, method_name + ".py")
        else:
            module_name = _module_name_from_stem(cls.__module__)
            try:
                file_path = inspect.getfile(cls)
            except (TypeError, OSError):
                file_path = os.path.join(tests_dir, cls.__module__ + ".py")
        results.append(
            UnitTestCaseResult(
                test_id=test_id,
                name=method_name,
                scenario_type=_scenario_type(method_name),
                file_path=_relative_path(file_path),
                passed=test_id in passed_ids,
                module_name=module_name,
            )
        )
    return results


def build_reports(results: List[UnitTestCaseResult]) -> List[LocalScoreReport]:
    """Compute one LocalScoreReport per functional module."""
    grouped: Dict[str, List[UnitTestCaseResult]] = {}
    for result in results:
        grouped.setdefault(result.module_name, []).append(result)

    generated_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if not grouped:
        return []

    module_total = TOTAL_SCORE / len(grouped)
    reports: List[LocalScoreReport] = []
    for module_name in sorted(grouped):
        cases = grouped[module_name]
        total = len(cases)
        passed = sum(1 for case in cases if case.passed)
        pass_rate = passed / total if total else 0.0
        reports.append(
            LocalScoreReport(
                report_id=uuid.uuid4().hex,
                module_name=module_name,
                pass_rate=round(pass_rate, 4),
                score=round(pass_rate * module_total, 2),
                total_score=round(module_total, 2),
                generated_at=generated_at,
            )
        )
    return reports


def compute_total_score(reports: List[LocalScoreReport]) -> float:
    return round(sum(report.score for report in reports), 2)


def build_identity_marker(
    employee_id: Optional[str] = None, name: Optional[str] = None
) -> str:
    """Build a filesystem-safe identity marker from employee ID and name."""
    parts = [part.strip() for part in (employee_id, name) if part and part.strip()]
    if not parts:
        return "anonymous"
    marker = re.sub(r"[^A-Za-z0-9._-]+", "_", "_".join(parts)).strip("_")
    return marker or "anonymous"


def format_summary(payload: dict) -> str:
    """Render a human-readable summary of a scoring payload."""
    lines = [
        "=" * 60,
        "Local Score Report",
        "=" * 60,
        f"Identity       : {payload['submission']['identityMarker']}",
        f"Submission ID  : {payload['submission']['submissionId']}",
        f"Generated at   : {payload['submission']['submittedAt']}",
        "-" * 60,
        f"{'Module':<20}{'Passed':>10}{'Pass rate':>12}{'Score':>10}{'Max':>8}",
    ]
    for report in payload["reports"]:
        cases = [c for c in payload["unitTests"] if c["moduleName"] == report["moduleName"]]
        passed = sum(1 for c in cases if c["passed"])
        lines.append(
            f"{report['moduleName']:<20}"
            f"{str(passed) + '/' + str(len(cases)):>10}"
            f"{report['passRate'] * 100:>11.1f}%"
            f"{report['score']:>10.2f}"
            f"{report['totalScore']:>8.2f}"
        )
    lines.append("-" * 60)
    failed = [c for c in payload["unitTests"] if not c["passed"]]
    if failed:
        lines.append("Failed test cases:")
        for case in failed:
            lines.append(f"  - {case['testId']} ({case['scenarioType']})")
        lines.append("-" * 60)
    lines.append(f"TOTAL SCORE    : {payload['totalScore']:.2f} / {payload['maxScore']:.2f}")
    lines.append("=" * 60)
    return "\n".join(lines)


def run_scoring(
    employee_id: Optional[str] = None,
    name: Optional[str] = None,
    tests_dir: str = TESTS_DIR,
    stream: Optional[TextIO] = None,
) -> dict:
    """Run tests, build reports, print a summary and return the payload.

    The returned dict contains: submission, user, reports, unitTests,
    totalScore, maxScore and allPassed.
    """
    results = run_unit_tests(tests_dir)
    reports = build_reports(results)
    total = compute_total_score(reports)
    submitted_at = datetime.now(timezone.utc).isoformat(timespec="seconds")

    payload = {
        "submission": {
            "submissionId": uuid.uuid4().hex,
            "submittedAt": submitted_at,
            "identityMarker": build_identity_marker(employee_id, name),
        },
        "user": {
            "employeeId": employee_id,
            "name": name,
        },
        "reports": [report.to_dict() for report in reports],
        "unitTests": [result.to_dict() for result in results],
        "totalScore": total,
        "maxScore": TOTAL_SCORE,
        "allPassed": bool(results) and all(result.passed for result in results),
    }
    out = stream if stream is not None else sys.stdout
    print(format_summary(payload), file=out)
    return payload


def write_json(payload: dict, output_path: str) -> None:
    """Write *payload* as UTF-8 JSON, creating parent directories if needed."""
    directory = os.path.dirname(os.path.abspath(output_path))
    os.makedirs(directory, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


if __name__ == "__main__":
    sys.exit(0 if run_scoring()["allPassed"] else 1)
