"""Local scoring: runs unit tests, computes module pass rates and saves reports."""

import datetime as _dt
import io
import json
import os
import re
import statistics
import sys
import unittest
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional, Tuple

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")
DEFAULT_REPORT_DIR = os.path.join(PROJECT_ROOT, "reports")
FUNCTIONAL_MODULES: Tuple[str, ...] = ("utils",)


@dataclass
class UnitTestRecord:
    """Result of a single unit test."""

    testId: str
    scenarioType: str
    passed: bool
    module: str = ""


@dataclass
class ScoreReport:
    """Score report for one run."""

    modulePassRates: Dict[str, float] = field(default_factory=dict)
    totalScore: float = 0.0
    generatedAt: str = ""
    submittedAt: str = ""
    employeeId: str = ""
    name: str = ""
    identityMarker: str = ""
    testCounts: Dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


def sanitize_identity(employee_id: str, name: str) -> str:
    """Build a filesystem-safe identity marker."""
    raw = f"{employee_id}_{name}".strip("_")
    marker = re.sub(r"[^A-Za-z0-9_-]+", "_", raw).strip("_")
    return marker or "anonymous"


def _flatten(suite: unittest.TestSuite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _flatten(item)
        else:
            yield item


def _module_key(test: unittest.TestCase) -> str:
    """Map a test case to a functional module name (e.g. test_utils -> utils)."""
    if type(test).__name__ == "_FailedTest":
        test_id = getattr(test, "_testMethodName", "")
    else:
        test_id = test.id()
    head = test_id.split(".")[0]
    if head.startswith("test_"):
        head = head[len("test_"):]
    return head


def _scenario_type(test_id: str) -> str:
    lowered = test_id.lower()
    if "error" in lowered or "invalid" in lowered or "exception" in lowered or "abnormal" in lowered:
        return "abnormal"
    if "boundary" in lowered or "edge" in lowered or "empty" in lowered:
        return "boundary"
    return "normal"


class ScoringScript:
    """Runs the unit test suite and produces score reports."""

    def __init__(self, script_name: str = "scoring.py",
                 script_path: Optional[str] = None,
                 tests_dir: str = TESTS_DIR,
                 modules: Tuple[str, ...] = FUNCTIONAL_MODULES):
        self.script_name = script_name
        self.script_path = script_path or os.path.abspath(__file__)
        self.tests_dir = tests_dir
        self.modules = modules

    def collect_results(self) -> List[UnitTestRecord]:
        """Run all unit tests in tests/ and return one record per test."""
        if not os.path.isdir(self.tests_dir):
            return []
        if PROJECT_ROOT not in sys.path:
            sys.path.insert(0, PROJECT_ROOT)

        loader = unittest.TestLoader()
        suite = loader.discover(start_dir=self.tests_dir,
                                pattern="test_*.py",
                                top_level_dir=self.tests_dir)
        cases = list(_flatten(suite))

        runner = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0)
        result = runner.run(suite)

        failed_ids = set()
        for test, _ in list(result.failures) + list(result.errors):
            failed_ids.add(test.id())
            if type(test).__name__ == "_FailedTest":
                failed_ids.add(getattr(test, "_testMethodName", ""))

        records: List[UnitTestRecord] = []
        for case in cases:
            test_id = case.id()
            if type(case).__name__ == "_FailedTest":
                test_id = getattr(case, "_testMethodName", test_id)
            passed = test_id not in failed_ids and case.id() not in failed_ids
            records.append(UnitTestRecord(
                testId=test_id,
                scenarioType=_scenario_type(test_id),
                passed=passed,
                module=_module_key(case),
            ))
        return records

    def compute_report(self, records: List[UnitTestRecord],
                       employee_id: str = "", name: str = "") -> ScoreReport:
        """Compute per-module pass rates (0-100) and total score."""
        rates: Dict[str, float] = {}
        counts: Dict[str, int] = {}
        for module in self.modules:
            module_records = [r for r in records if r.module == module]
            counts[module] = len(module_records)
            if not module_records:
                rates[module] = 0.0
                continue
            passed = sum(1 for r in module_records if r.passed)
            rates[module] = round(passed / len(module_records) * 100.0, 2)

        total = round(statistics.fmean(rates.values()), 2) if rates else 0.0
        now = _dt.datetime.now().isoformat(timespec="seconds")
        return ScoreReport(
            modulePassRates=rates,
            totalScore=total,
            generatedAt=now,
            submittedAt=now,
            employeeId=employee_id,
            name=name,
            identityMarker=sanitize_identity(employee_id, name),
            testCounts=counts,
        )

    def save_report(self, report: ScoreReport, output_dir: str = DEFAULT_REPORT_DIR) -> str:
        """Write the report as JSON and return the file path."""
        os.makedirs(output_dir, exist_ok=True)
        stamp = _dt.datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"score_{report.identityMarker}_{stamp}.json"
        path = os.path.join(output_dir, filename)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(report.to_dict(), handle, indent=2, ensure_ascii=False)
        return path

    def run(self, employee_id: str = "", name: str = "",
            output_dir: str = DEFAULT_REPORT_DIR) -> Tuple[ScoreReport, str, List[UnitTestRecord]]:
        """Run tests, compute the report, save it and return all results."""
        records = self.collect_results()
        report = self.compute_report(records, employee_id, name)
        path = self.save_report(report, output_dir)
        return report, path, records
