"""Local scoring: runs unit tests, computes module pass rates and total score."""

import datetime as _dt
import io
import json
import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT_DIR / "src"
TESTS_DIR = ROOT_DIR / "tests"

MODULE_NAMES = [
    "compare_numbers",
    "filter_data",
    "create_adder",
    "extract_unique",
    "recursive_replace",
    "batch_map_replace",
]
TOTAL_SCORE = 100.0
MODULE_WEIGHT = TOTAL_SCORE / len(MODULE_NAMES)


class OutcomeRecorder(unittest.TestResult):
    """TestResult that records a pass/fail boolean for each test id."""

    def __init__(self):
        super().__init__(stream=io.StringIO(), descriptions=False, verbosity=0)
        self.outcomes = {}

    def _record(self, test, passed):
        self.outcomes[test.id()] = passed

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


def _ensure_import_paths():
    for path in (str(SRC_DIR), str(TESTS_DIR)):
        if path not in sys.path:
            sys.path.insert(0, path)


def run_unit_tests():
    """Discover and run all unit tests in tests/. Returns an OutcomeRecorder."""
    _ensure_import_paths()
    loader = unittest.TestLoader()
    if TESTS_DIR.is_dir():
        suite = loader.discover(
            start_dir=str(TESTS_DIR),
            pattern="test*.py",
            top_level_dir=str(TESTS_DIR),
        )
    else:
        suite = unittest.TestSuite()
    result = OutcomeRecorder()
    suite.run(result)
    return result


def module_for_test(test_id):
    """Map a test id (e.g. 'test_utils.TestCompareNumbers.test_x') to a module name."""
    parts = test_id.split(".")
    class_name = parts[-2] if len(parts) >= 2 else test_id
    candidates = [class_name, test_id]
    for candidate in candidates:
        normalized = candidate.lower().replace("_", "")
        for module in MODULE_NAMES:
            if module.replace("_", "") in normalized:
                return module
    return None


def build_report(result, employee_id=None, name=None, command_line=""):
    """Build a score report dictionary from test outcomes."""
    module_scores = []
    total_score = 0.0
    for module in MODULE_NAMES:
        ids = [tid for tid in result.outcomes if module_for_test(tid) == module]
        total = len(ids)
        passed = sum(1 for tid in ids if result.outcomes[tid])
        pass_rate = passed / total if total else 0.0
        score = round(pass_rate * MODULE_WEIGHT, 2)
        total_score += score
        module_scores.append(
            {
                "module": module,
                "tests": total,
                "passed": passed,
                "failed": total - passed,
                "pass_rate": round(pass_rate * 100.0, 2),
                "score": score,
                "max_score": round(MODULE_WEIGHT, 2),
            }
        )
    return {
        "participant": {"employee_id": employee_id, "name": name},
        "generated_at": _dt.datetime.now().isoformat(timespec="seconds"),
        "command_line": command_line,
        "modules": module_scores,
        "total_tests": len(result.outcomes),
        "total_passed": sum(1 for v in result.outcomes.values() if v),
        "total_score": round(total_score, 2),
        "max_score": TOTAL_SCORE,
    }


def format_text_report(report):
    """Render the score report as human-readable text."""
    participant = report["participant"]
    lines = [
        "=" * 72,
        "LOCAL SCORE REPORT",
        "=" * 72,
        f"Employee ID : {participant.get('employee_id') or '-'}",
        f"Name        : {participant.get('name') or '-'}",
        f"Generated   : {report['generated_at']}",
        "-" * 72,
        f"{'Module':<22}{'Tests':>7}{'Passed':>8}{'Failed':>8}{'Pass %':>9}{'Score':>9}",
        "-" * 72,
    ]
    for m in report["modules"]:
        lines.append(
            f"{m['module']:<22}{m['tests']:>7}{m['passed']:>8}{m['failed']:>8}"
            f"{m['pass_rate']:>8.2f}%{m['score']:>9.2f}"
        )
    lines.extend(
        [
            "-" * 72,
            f"Total tests: {report['total_tests']}  Passed: {report['total_passed']}",
            f"TOTAL SCORE: {report['total_score']:.2f} / {report['max_score']:.2f}",
            "=" * 72,
        ]
    )
    return "\n".join(lines)


def format_json_report(report):
    """Render the score report as a JSON string."""
    return json.dumps(report, indent=2, ensure_ascii=False)
