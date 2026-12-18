"""Local automated scoring for the data processing platform.

Runs every unit test under the ``tests/`` directory, computes per-module pass
rates and scores, and renders a text or JSON report.
"""

import contextlib
import datetime
import io
import json
import os
import sys
import unittest
import uuid

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")

if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

_FAILED_TEST_PREFIX = "unittest.loader._FailedTest."
_ABNORMAL_KEYWORDS = ("invalid", "error", "raise", "type", "abnormal", "fail", "bad", "wrong", "non")
_BOUNDARY_KEYWORDS = ("boundary", "edge", "empty", "zero", "limit", "single", "large", "max", "min")
SUPPORTED_FORMATS = ("text", "json")


def _now():
    return datetime.datetime.now().isoformat(timespec="seconds")


def _module_label(module):
    """Map a test module name such as ``test_utils`` to a platform module label ``utils``."""
    if module.startswith("test_"):
        return module[len("test_"):]
    return module


def _split_test_id(test_id):
    """Return (module label, test name) for a unittest test id."""
    if test_id.startswith(_FAILED_TEST_PREFIX):
        module = test_id[len(_FAILED_TEST_PREFIX):]
        return _module_label(module.split(".")[0]), module
    if test_id.endswith(")") and "(" in test_id:
        idx = test_id.rindex("(")
        inside = test_id[idx + 1:-1]
        return _module_label(inside.split(".")[0]), test_id[:idx].strip()
    parts = test_id.split(".")
    return _module_label(parts[0]), parts[-1]


def _scenario_type(test_name):
    lowered = test_name.lower()
    if any(k in lowered for k in _ABNORMAL_KEYWORDS):
        return "abnormal"
    if any(k in lowered for k in _BOUNDARY_KEYWORDS):
        return "boundary"
    return "normal"


class _OutcomeResult(unittest.TestResult):
    """Test result that records the pass/fail outcome of every test."""

    def __init__(self):
        super().__init__()
        self.outcomes = {}

    def _record(self, test, passed):
        test_id = test.id()
        module, name = _split_test_id(test_id)
        self.outcomes[test_id] = {
            "module": module,
            "testName": name,
            "passed": bool(passed),
        }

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
            parent = getattr(subtest, "test_case", None) or test
            self._record(parent, False)


def collect_outcomes():
    """Discover and run all tests in ``tests/`` and return a list of outcome dicts.

    Each dict contains: module, testName, passed.
    """
    if not os.path.isdir(TESTS_DIR):
        return []
    result = _OutcomeResult()
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=TESTS_DIR, pattern="test_*.py", top_level_dir=TESTS_DIR)
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        suite.run(result)
    return sorted(result.outcomes.values(), key=lambda o: (o["module"], o["testName"]))


def build_report(outcomes, identity=None, started=None, finished=None, fmt="json"):
    """Build a score report dictionary from test outcomes.

    Module score = module pass rate * 100; total score = mean of module scores.
    """
    if fmt not in SUPPORTED_FORMATS:
        raise ValueError("unsupported report format: {}".format(fmt))

    modules = {}
    for outcome in outcomes:
        modules.setdefault(outcome["module"], []).append(outcome)

    module_scores = []
    for name in sorted(modules):
        items = modules[name]
        total = len(items)
        passed = sum(1 for i in items if i["passed"])
        rate = passed / total if total else 0.0
        module_scores.append({
            "name": name,
            "totalTests": total,
            "passedTests": passed,
            "passRate": round(rate, 4),
            "score": round(rate * 100, 2),
        })

    if module_scores:
        total_score = round(sum(m["score"] for m in module_scores) / len(module_scores), 2)
    else:
        total_score = 0.0

    all_total = len(outcomes)
    all_passed = sum(1 for o in outcomes if o["passed"])
    overall = round(all_passed / all_total, 4) if all_total else 0.0

    unit_tests = [
        {
            "module": o["module"],
            "testName": o["testName"],
            "scenarioType": _scenario_type(o["testName"]),
            "passed": o["passed"],
        }
        for o in outcomes
    ]

    now = _now()
    return {
        "runId": uuid.uuid4().hex[:12],
        "identity": identity,
        "startTime": started or now,
        "endTime": finished or now,
        "passRate": overall,
        "totalScore": total_score,
        "moduleScores": module_scores,
        "unitTests": unit_tests,
        "generatedAt": now,
        "format": fmt,
    }


def run_scoring(employee_id=None, name=None, fmt="text"):
    """Run all unit tests, compute scores, and return the report dictionary."""
    identity = None
    if employee_id or name:
        identity = {"employeeId": employee_id, "name": name}
    started = _now()
    outcomes = collect_outcomes()
    finished = _now()
    return build_report(outcomes, identity=identity, started=started, finished=finished, fmt=fmt)


def format_text(report):
    """Render a report as human-readable text."""
    lines = []
    lines.append("=" * 60)
    lines.append("Data Processing Platform - Score Report")
    lines.append("=" * 60)
    lines.append("Run ID      : {}".format(report["runId"]))
    identity = report.get("identity")
    if identity:
        lines.append("Submitter   : {} ({})".format(identity.get("name") or "-",
                                                    identity.get("employeeId") or "-"))
    else:
        lines.append("Submitter   : anonymous")
    lines.append("Started     : {}".format(report["startTime"]))
    lines.append("Finished    : {}".format(report["endTime"]))
    lines.append("")
    lines.append("{:<20}{:>8}{:>8}{:>12}{:>10}".format("Module", "Tests", "Passed", "PassRate", "Score"))
    lines.append("-" * 58)
    for m in report["moduleScores"]:
        lines.append("{:<20}{:>8}{:>8}{:>11.2f}%{:>10.2f}".format(
            m["name"], m["totalTests"], m["passedTests"], m["passRate"] * 100, m["score"]))
    if not report["moduleScores"]:
        lines.append("(no tests found)")
    lines.append("-" * 58)
    lines.append("Overall pass rate : {:.2f}%".format(report["passRate"] * 100))
    lines.append("Total score       : {:.2f}".format(report["totalScore"]))

    failed = [t for t in report["unitTests"] if not t["passed"]]
    if failed:
        lines.append("")
        lines.append("Failed / skipped tests:")
        for t in failed:
            lines.append("  - {}.{} [{}]".format(t["module"], t["testName"], t["scenarioType"]))
    lines.append("=" * 60)
    return "\n".join(lines)


def render_report(report, fmt=None):
    """Render a report in the requested format ('text' or 'json')."""
    fmt = fmt or report.get("format", "json")
    if fmt == "text":
        return format_text(report)
    if fmt == "json":
        return json.dumps(report, indent=2, ensure_ascii=False)
    raise ValueError("unsupported report format: {}".format(fmt))


def save_report(report, path, fmt=None):
    """Write the rendered report to ``path``."""
    content = render_report(report, fmt)
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(content)
        fh.write("\n")
    return path
