"""Local test execution and scoring.

Runs the unit tests under the project's tests/ directory, groups the results
by module and function, and produces a JSON score report with per-module and
total scores (0-100).
"""

import datetime
import io
import json
import os
import sys
import time
import traceback
import unittest
from typing import Any, Dict, List, Optional, Tuple

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

PROJECT_ROOT = os.path.dirname(SRC_DIR)
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")
KNOWN_MODULES = ["utils"]


class RecordingResult(unittest.TextTestResult):
    """TextTestResult that additionally records each test outcome."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.records: List[Dict[str, Any]] = []
        self._starts: Dict[str, float] = {}

    def startTest(self, test):
        self._starts[test.id()] = time.perf_counter()
        super().startTest(test)

    def _record(self, test, status, err=None):
        start = self._starts.pop(test.id(), time.perf_counter())
        duration_ms = int((time.perf_counter() - start) * 1000)
        error_message = ""
        if err is not None:
            error_message = "".join(traceback.format_exception_only(err[0], err[1])).strip()
        cls = test.__class__
        module_name = cls.__module__.split(".")[-1]
        if module_name.startswith("test_"):
            module_name = module_name[len("test_"):]
        self.records.append({
            "id": test.id(),
            "module": module_name,
            "function": cls.__name__,
            "status": status,
            "durationMs": duration_ms,
            "errorMessage": error_message,
        })

    def addSuccess(self, test):
        super().addSuccess(test)
        self._record(test, "passed")

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self._record(test, "failed", err)

    def addError(self, test, err):
        super().addError(test, err)
        self._record(test, "error", err)

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self._record(test, "skipped")


def run_test_suite(stream=None, verbosity: int = 0) -> Optional[RecordingResult]:
    """Discover and run tests in tests/. Returns the result, or None if tests/ is missing."""
    if not os.path.isdir(TESTS_DIR):
        return None
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=TESTS_DIR, pattern="test_*.py", top_level_dir=TESTS_DIR)
    runner = unittest.TextTestRunner(
        stream=stream if stream is not None else io.StringIO(),
        verbosity=verbosity,
        resultclass=RecordingResult,
    )
    return runner.run(suite)


def _summarize(records: List[Dict[str, Any]]) -> Tuple[int, int, float]:
    total = len(records)
    passed = sum(1 for r in records if r["status"] == "passed")
    rate = passed / total if total else 0.0
    return total, passed, rate


def compute_module_scores(records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Compute per-module pass rates and scores. Each known module has equal weight."""
    modules: Dict[str, List[Dict[str, Any]]] = {name: [] for name in KNOWN_MODULES}
    for record in records:
        modules.setdefault(record["module"], []).append(record)

    weight = 100.0 / len(modules)
    result = []
    for name, recs in modules.items():
        total, passed, rate = _summarize(recs)
        functions: Dict[str, List[Dict[str, Any]]] = {}
        for r in recs:
            functions.setdefault(r["function"], []).append(r)
        function_list = []
        for fn_name, fn_recs in sorted(functions.items()):
            f_total, f_passed, f_rate = _summarize(fn_recs)
            function_list.append({
                "name": fn_name,
                "testCount": f_total,
                "passed": f_passed,
                "passRate": round(f_rate, 4),
            })
        result.append({
            "name": name,
            "testCount": total,
            "passed": passed,
            "passRate": round(rate, 4),
            "weight": round(weight, 2),
            "score": round(rate * weight, 2),
            "functions": function_list,
        })
    return result


def build_report(records: List[Dict[str, Any]], employee_id: str, name: str,
                 tests_found: bool) -> Dict[str, Any]:
    module_scores = compute_module_scores(records)
    total_score = round(sum(m["score"] for m in module_scores), 2)
    return {
        "generatedAt": datetime.datetime.now().isoformat(),
        "outputFormat": "json",
        "employeeId": employee_id,
        "name": name,
        "testsFound": tests_found,
        "totalScore": total_score,
        "moduleScores": module_scores,
        "testResults": records,
    }


def run_scoring(output_dir: str, employee_id: str = "anonymous",
                name: str = "anonymous") -> Tuple[Dict[str, Any], str]:
    """Run tests, compute scores, write a JSON report, and return (report, path)."""
    result = run_test_suite(stream=None, verbosity=0)
    records = result.records if result is not None else []
    report = build_report(records, employee_id, name, tests_found=result is not None)

    os.makedirs(output_dir, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_id = "".join(c if c.isalnum() or c in "-_" else "_" for c in employee_id)
    path = os.path.join(output_dir, f"score_{safe_id}_{stamp}.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
    return report, path


def format_report(report: Dict[str, Any]) -> str:
    lines = [
        "=== Score Report ===",
        f"Employee ID : {report['employeeId']}",
        f"Name        : {report['name']}",
        f"Generated at: {report['generatedAt']}",
    ]
    if not report["testsFound"]:
        lines.append("WARNING: tests/ directory not found; no tests were executed.")
    lines.append("")
    lines.append(f"{'Module':<12}{'Tests':>8}{'Passed':>8}{'PassRate':>10}{'Score':>10}")
    for m in report["moduleScores"]:
        lines.append(
            f"{m['name']:<12}{m['testCount']:>8}{m['passed']:>8}"
            f"{m['passRate'] * 100:>9.2f}%{m['score']:>10.2f}"
        )
        for fn in m["functions"]:
            lines.append(
                f"  - {fn['name']:<30}{fn['testCount']:>5} tests  "
                f"{fn['passed']:>3} passed  {fn['passRate'] * 100:>6.2f}%"
            )
    lines.append("")
    lines.append(f"Total score: {report['totalScore']:.2f} / 100")
    return "\n".join(lines)
