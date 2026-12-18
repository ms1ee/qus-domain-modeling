"""Local scoring engine.

Discovers and runs the unit tests in the tests/ directory, records per-test
outcomes, groups them by test module, and computes module pass rates, module
scores and a total score (out of 100). Standard library only.
"""

import datetime
import json
import os
import sys
import time
import traceback
import unittest
import uuid
from dataclasses import asdict, dataclass

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(SRC_DIR)
TESTS_DIR = os.path.join(ROOT_DIR, "tests")

if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

_VI = sys.version_info
PLATFORM_INFO = {
    "name": "Localized Data Processing and Automated Testing Platform",
    "version": "1.0.0",
    "pythonVersion": f"{_VI.major}.{_VI.minor}.{_VI.micro}",
}


@dataclass
class TestOutcome:
    """Result of a single unit test (TestResult)."""

    module: str
    name: str
    passed: bool
    durationMs: float
    errorMessage: str


def _format_exception(err):
    exc_type, exc_value, _ = err
    return "".join(traceback.format_exception_only(exc_type, exc_value)).strip()


class RecordingResult(unittest.TestResult):
    """unittest result that records a TestOutcome for every test."""

    def __init__(self):
        super().__init__()
        self.outcomes = []
        self._started_at = 0.0

    def startTest(self, test):  # noqa: N802 - unittest API
        super().startTest(test)
        self._started_at = time.perf_counter()

    def _elapsed_ms(self):
        return (time.perf_counter() - self._started_at) * 1000.0

    def _record(self, test, passed, message):
        if isinstance(test, unittest.TestCase):
            module = type(test).__module__.split(".")[-1]
        else:
            module = "import_errors"
        self.outcomes.append(
            TestOutcome(
                module=module,
                name=test.id(),
                passed=passed,
                durationMs=round(self._elapsed_ms(), 3),
                errorMessage=message,
            )
        )

    def addSuccess(self, test):  # noqa: N802
        super().addSuccess(test)
        self._record(test, True, "")

    def addFailure(self, test, err):  # noqa: N802
        super().addFailure(test, err)
        self._record(test, False, _format_exception(err))

    def addError(self, test, err):  # noqa: N802
        super().addError(test, err)
        self._record(test, False, _format_exception(err))

    def addSkip(self, test, reason):  # noqa: N802
        super().addSkip(test, reason)
        self._record(test, False, f"skipped: {reason}")


def run_tests():
    """Discover and run all tests under tests/, returning the list of TestOutcome."""
    if not os.path.isdir(TESTS_DIR):
        raise FileNotFoundError(f"tests directory not found: {TESTS_DIR}")
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=TESTS_DIR, pattern="test*.py", top_level_dir=TESTS_DIR)
    result = RecordingResult()
    suite.run(result)
    return result.outcomes


def summarize(outcomes):
    """Compute per-module scores and the total score.

    Each module's pass rate = passed / total; module score = pass rate * 100.
    Total score = mean of module scores (0.0 when there are no tests).
    """
    groups = {}
    for outcome in outcomes:
        entry = groups.setdefault(outcome.module, {"total": 0, "passed": 0})
        entry["total"] += 1
        if outcome.passed:
            entry["passed"] += 1

    module_scores = []
    for module in sorted(groups):
        total = groups[module]["total"]
        passed = groups[module]["passed"]
        rate = passed / total if total else 0.0
        module_scores.append(
            {
                "module": module,
                "total": total,
                "passed": passed,
                "passRate": round(rate, 4),
                "score": round(rate * 100.0, 2),
            }
        )

    if module_scores:
        total_score = round(sum(m["score"] for m in module_scores) / len(module_scores), 2)
    else:
        total_score = 0.0
    return module_scores, total_score


def build_report(outcomes, employee_id=None, name=None, command_line="", output_format="text"):
    """Assemble a ScoreReport dictionary including identity and submission info."""
    now = datetime.datetime.now()
    module_scores, total_score = summarize(outcomes)
    tests_run = len(outcomes)
    passed = sum(1 for o in outcomes if o.passed)
    return {
        "platform": dict(PLATFORM_INFO),
        "user": {
            "employeeId": employee_id if employee_id else "N/A",
            "name": name if name else "N/A",
        },
        "submission": {
            "submissionId": uuid.uuid4().hex,
            "submittedAt": now.isoformat(timespec="seconds"),
            "commandLineArgs": command_line,
        },
        "generatedAt": now.isoformat(timespec="seconds"),
        "outputFormat": output_format,
        "modules": module_scores,
        "totalScore": total_score,
        "summary": {
            "testsRun": tests_run,
            "passed": passed,
            "failed": tests_run - passed,
            "passRate": round(passed / tests_run, 4) if tests_run else 0.0,
        },
        "tests": [asdict(o) for o in outcomes],
    }


def write_json(report, path):
    """Write the report as JSON to the given path."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, ensure_ascii=False)


def run_scoring(employee_id=None, name=None, command_line="", output_format="text", output_path=None):
    """Run tests, build the report, and optionally archive it as JSON.

    Returns the report dictionary. Printing is handled by the caller (cli).
    """
    outcomes = run_tests()
    report = build_report(
        outcomes,
        employee_id=employee_id,
        name=name,
        command_line=command_line,
        output_format=output_format,
    )
    if output_path:
        write_json(report, output_path)
    return report


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Run tests and produce a local score report.")
    parser.add_argument("--employee-id", dest="employee_id", default=None)
    parser.add_argument("--name", dest="name", default=None)
    parser.add_argument("--output", dest="output_path", default=None)
    parser.add_argument("--format", dest="output_format", choices=["text", "json"], default="text")
    ns = parser.parse_args()
    rep = run_scoring(
        employee_id=ns.employee_id,
        name=ns.name,
        command_line=" ".join(sys.argv[1:]),
        output_format=ns.output_format,
        output_path=ns.output_path,
    )
    if ns.output_format == "json":
        print(json.dumps(rep, indent=2, ensure_ascii=False))
    else:
        for m in rep["modules"]:
            print(f"{m['module']}: {m['passed']}/{m['total']} score {m['score']:.2f}")
        print(f"Total score: {rep['totalScore']:.2f} / 100")
    sys.exit(0 if rep["summary"]["failed"] == 0 and rep["summary"]["testsRun"] > 0 else 1)
