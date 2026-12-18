"""Local scoring: runs the unit tests in tests/ and computes pass rates.

Each test module (tests/test_*.py) is treated as one functional module.
Pass rates are reported per module and as a total score, and the report
can be archived as JSON together with the submitter's identity.
"""

import json
import os
import re
import sys
import unittest
from collections import OrderedDict
from datetime import datetime

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(ROOT_DIR, "src")
TESTS_DIR = os.path.join(ROOT_DIR, "tests")
REPORTS_DIR = os.path.join(ROOT_DIR, "reports")


def ensure_import_paths():
    """Make both the project root and src/ importable for the test modules."""
    for path in (SRC_DIR, ROOT_DIR):
        if path not in sys.path:
            sys.path.insert(0, path)


def discover_suite(tests_dir=TESTS_DIR):
    """Discover all test_*.py tests in tests_dir and return a unittest suite."""
    if not os.path.isdir(tests_dir):
        raise FileNotFoundError("tests directory not found: {}".format(tests_dir))
    ensure_import_paths()
    loader = unittest.TestLoader()
    return loader.discover(start_dir=tests_dir, pattern="test_*.py", top_level_dir=tests_dir)


def _module_name_of(test):
    """Return the short name of the functional module a test belongs to."""
    if isinstance(test, unittest.loader._FailedTest):
        return str(test._testMethodName).split(".")[-1]
    if isinstance(test, unittest.TestCase):
        return type(test).__module__.split(".")[-1]
    return "setup_errors"


def _test_id_of(test):
    try:
        return str(test.id())
    except Exception:
        return str(test)


class ScoreResult(unittest.TestResult):
    """TestResult that records a pass/fail outcome for every test id."""

    def __init__(self):
        super().__init__()
        self.outcomes = OrderedDict()  # test id -> (module, passed)

    def _record(self, test, passed):
        key = _test_id_of(test)
        if key in self.outcomes:
            module, previous = self.outcomes[key]
            self.outcomes[key] = (module, previous and passed)
        else:
            self.outcomes[key] = (_module_name_of(test), passed)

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

    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, err)
        if err is not None:
            self._record(test, False)


def collect_outcomes(tests_dir=TESTS_DIR):
    """Run all tests and return a list of (module, test_id, passed) tuples."""
    suite = discover_suite(tests_dir)
    result = ScoreResult()
    suite.run(result)
    return [(module, key, passed) for key, (module, passed) in result.outcomes.items()]


def _rate(passed, total):
    if total == 0:
        return 0.0
    return round(passed / total * 100.0, 2)


def build_report(outcomes, identity):
    """Build a score report dictionary from test outcomes."""
    modules = OrderedDict()
    for module, test_id, passed in outcomes:
        entry = modules.setdefault(module, {"total": 0, "passed": 0, "failed": 0,
                                            "pass_rate": 0.0, "failed_tests": []})
        entry["total"] += 1
        if passed:
            entry["passed"] += 1
        else:
            entry["failed"] += 1
            entry["failed_tests"].append(test_id)
    for entry in modules.values():
        entry["pass_rate"] = _rate(entry["passed"], entry["total"])

    total = sum(e["total"] for e in modules.values())
    passed = sum(e["passed"] for e in modules.values())
    return {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "identity": identity,
        "modules": modules,
        "summary": {
            "total": total,
            "passed": passed,
            "failed": total - passed,
            "total_score": _rate(passed, total),
        },
    }


def format_report(report):
    """Return a human-readable text version of a score report."""
    identity = report["identity"]
    lines = [
        "=" * 64,
        "Local Score Report",
        "User ID : {}".format(identity.get("user_id")),
        "Name    : {}".format(identity.get("name")),
        "Time    : {}".format(report["generated_at"]),
        "=" * 64,
        "{:<32} {:>7} {:>7} {:>7} {:>9}".format("Module", "Total", "Passed", "Failed", "Score"),
        "-" * 64,
    ]
    for name, entry in report["modules"].items():
        lines.append("{:<32} {:>7} {:>7} {:>7} {:>8.2f}%".format(
            name, entry["total"], entry["passed"], entry["failed"], entry["pass_rate"]))
        for failed in entry["failed_tests"]:
            lines.append("    FAILED: {}".format(failed))
    summary = report["summary"]
    lines.append("-" * 64)
    lines.append("{:<32} {:>7} {:>7} {:>7} {:>8.2f}%".format(
        "TOTAL", summary["total"], summary["passed"], summary["failed"], summary["total_score"]))
    lines.append("=" * 64)
    return "\n".join(lines)


def _safe(text):
    return re.sub(r"[^A-Za-z0-9_-]+", "_", str(text)).strip("_") or "anonymous"


def archive_report(report, path=None):
    """Write the report as JSON. Returns the path written."""
    if path is None:
        os.makedirs(REPORTS_DIR, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        identity = report["identity"]
        filename = "score_{}_{}_{}.json".format(
            _safe(identity.get("user_id")), _safe(identity.get("name")), stamp)
        path = os.path.join(REPORTS_DIR, filename)
    else:
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, ensure_ascii=False)
    return path


def run_score(identity, tests_dir=TESTS_DIR, output=None, archive=True):
    """Run the tests, build the report and optionally archive it.

    Returns (report, path_or_None).
    """
    outcomes = collect_outcomes(tests_dir)
    report = build_report(outcomes, identity)
    path = None
    if output is not None:
        path = archive_report(report, output)
    elif archive:
        path = archive_report(report)
    return report, path
