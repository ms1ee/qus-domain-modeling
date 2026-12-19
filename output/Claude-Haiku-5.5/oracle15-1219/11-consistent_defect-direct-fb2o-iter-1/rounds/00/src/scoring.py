"""Local scoring: runs the unit tests, computes per-module pass rates and writes a report."""

import datetime
import json
import os
import re
import sys
import unittest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")
REPORT_DIR = os.path.join(PROJECT_ROOT, "reports")

MODULES = (
    "compare_numbers",
    "filter_data",
    "create_adder",
    "extract_unique",
    "recursive_replace",
    "batch_map_replace",
)


class OutcomeCollector(unittest.TextTestResult):
    """TextTestResult that also records the pass/fail outcome of every test id."""

    def __init__(self, stream, descriptions, verbosity):
        super().__init__(stream, descriptions, verbosity)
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

    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, err)
        if err is not None:
            self._record(test, False)


def _ensure_paths():
    for path in (PROJECT_ROOT, TESTS_DIR):
        if path not in sys.path:
            sys.path.insert(0, path)


def discover_tests():
    """Discover all test_*.py files under tests/."""
    if not os.path.isdir(TESTS_DIR):
        return unittest.TestSuite()
    loader = unittest.TestLoader()
    return loader.discover(
        start_dir=TESTS_DIR,
        pattern="test_*.py",
        top_level_dir=TESTS_DIR,
    )


def run_tests(verbosity=1, stream=None):
    """Run all unit tests. Returns (suite, result)."""
    _ensure_paths()
    suite = discover_tests()
    runner = unittest.TextTestRunner(
        stream=stream or sys.stdout,
        verbosity=verbosity,
        resultclass=OutcomeCollector,
    )
    result = runner.run(suite)
    return suite, result


def _iter_cases(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _iter_cases(item)
        else:
            yield item


def _module_label(test_id):
    """Map a test id such as 'test_compare_numbers.TestX.test_y' to 'compare_numbers'."""
    for part in test_id.split("."):
        if part.startswith("test_"):
            return part[len("test_"):]
    return None


def compute_scores(suite, outcomes):
    """Compute per-module statistics and the total score (0-100)."""
    counts = {module: {"total": 0, "passed": 0} for module in MODULES}
    for case in _iter_cases(suite):
        test_id = case.id()
        label = _module_label(test_id)
        if label is None:
            continue
        entry = counts.setdefault(label, {"total": 0, "passed": 0})
        entry["total"] += 1
        if outcomes.get(test_id) is True:
            entry["passed"] += 1

    modules = {}
    rates = []
    for label, entry in counts.items():
        total = entry["total"]
        passed = entry["passed"]
        rate = passed / total if total else 0.0
        modules[label] = {
            "total_tests": total,
            "passed_tests": passed,
            "pass_rate": round(rate * 100, 2),
        }
        if label in MODULES:
            rates.append(rate)

    total_score = round(sum(rates) / len(MODULES) * 100, 2) if MODULES else 0.0
    total_tests = sum(m["total_tests"] for m in modules.values())
    passed_tests = sum(m["passed_tests"] for m in modules.values())
    return {
        "modules": modules,
        "total_tests": total_tests,
        "passed_tests": passed_tests,
        "total_score": total_score,
    }


def _safe_identifier(value):
    return re.sub(r"[^A-Za-z0-9_.-]", "_", str(value)) or "anonymous"


def build_report(suite, result, user_id, name):
    scores = compute_scores(suite, result.outcomes)
    return {
        "user_id": str(user_id),
        "name": str(name),
        "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
        "tests_run": result.testsRun,
        "all_tests_passed": result.wasSuccessful(),
        **scores,
    }


def write_report(report, report_dir=None):
    """Write the report as JSON and return the file path."""
    report_dir = report_dir or REPORT_DIR
    os.makedirs(report_dir, exist_ok=True)
    filename = f"score_{_safe_identifier(report['user_id'])}_{_safe_identifier(report['name'])}.json"
    path = os.path.join(report_dir, filename)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, ensure_ascii=False)
    return path


def format_summary(report):
    lines = [
        "=" * 60,
        "Local Score Report",
        f"User ID : {report['user_id']}",
        f"Name    : {report['name']}",
        f"Time    : {report['timestamp']}",
        "-" * 60,
        f"{'Module':<22}{'Passed':>8}{'Total':>8}{'Pass Rate':>12}",
    ]
    for label, info in report["modules"].items():
        lines.append(
            f"{label:<22}{info['passed_tests']:>8}{info['total_tests']:>8}"
            f"{info['pass_rate']:>11.2f}%"
        )
    lines.append("-" * 60)
    lines.append(
        f"Total tests passed: {report['passed_tests']}/{report['total_tests']}"
    )
    lines.append(f"TOTAL SCORE: {report['total_score']:.2f} / 100")
    lines.append("=" * 60)
    return "\n".join(lines)


def run_scoring(user_id="anonymous", name="anonymous", verbosity=1, report_dir=None):
    """Run tests, build the score report, write it to disk.

    Returns (report, report_path, result).
    """
    suite, result = run_tests(verbosity=verbosity)
    report = build_report(suite, result, user_id, name)
    path = write_report(report, report_dir)
    return report, path, result
