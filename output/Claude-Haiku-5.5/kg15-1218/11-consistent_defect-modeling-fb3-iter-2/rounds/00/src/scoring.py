"""Local scoring: runs the unit tests, groups results by module and computes scores."""

import datetime
import io
import json
import os
import re
import sys
import unittest
import uuid

from . import PLATFORM_NAME, __version__

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")
REPORTS_DIR = os.path.join(PROJECT_ROOT, "reports")
TEST_PATTERN = "test*.py"


def ensure_import_path(root=PROJECT_ROOT):
    """Make sure the project root is importable so tests can import src.*"""
    if root not in sys.path:
        sys.path.insert(0, root)


def build_suite(tests_dir=TESTS_DIR):
    """Discover all test modules in tests_dir and return a TestSuite."""
    if not os.path.isdir(tests_dir):
        return unittest.TestSuite()
    ensure_import_path()
    loader = unittest.TestLoader()
    return loader.discover(start_dir=tests_dir, pattern=TEST_PATTERN, top_level_dir=tests_dir)


def iter_tests(suite):
    """Yield every leaf test case of a (possibly nested) suite."""
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from iter_tests(item)
        else:
            yield item


def _case_id(test):
    """Return the identifier of the test case (subtests map to their parent case)."""
    return getattr(test, "test_case", test).id()


def _module_label(test):
    """Map a test case to a module label such as 'compare' for test_compare.py."""
    module = type(test).__module__
    if module == "unittest.loader":
        return "import_errors"
    if module.startswith("test_"):
        module = module[len("test_"):]
    return module


def default_report_path(employee_id=None):
    """Build a default JSON report path inside the reports/ directory."""
    label = employee_id if employee_id else "anonymous"
    label = re.sub(r"[^A-Za-z0-9_-]", "_", label)
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(REPORTS_DIR, f"score_{label}_{stamp}.json")


def run_scoring(employee_id=None, name=None, output_path=None, tests_dir=TESTS_DIR):
    """Run all tests, compute per-module pass rates and scores, and return a report dict.

    Module score = pass rate * 100 (tests that failed, errored or were skipped
    count as not passed). Total score = mean of the module scores.
    If output_path is given, the report is also written there as JSON.
    """
    suite = build_suite(tests_dir)
    tests = list(iter_tests(suite))

    failures = []
    skipped = []
    if tests:
        stream = io.StringIO()
        result = unittest.TextTestRunner(stream=stream, verbosity=0).run(suite)
        failures = list(result.failures) + list(result.errors)
        skipped = list(result.skipped)

    failed_ids = sorted({_case_id(test) for test, _ in failures})
    skipped_ids = {_case_id(test) for test, _ in skipped}
    failed_set = set(failed_ids)

    modules = {}
    for test in tests:
        label = _module_label(test)
        entry = modules.setdefault(label, {"name": label, "totalTests": 0, "passedTests": 0})
        entry["totalTests"] += 1
        case_id = _case_id(test)
        if case_id not in failed_set and case_id not in skipped_ids:
            entry["passedTests"] += 1

    module_list = []
    for label in sorted(modules):
        entry = modules[label]
        rate = entry["passedTests"] / entry["totalTests"] if entry["totalTests"] else 0.0
        entry["passRate"] = round(rate, 4)
        entry["score"] = round(rate * 100, 2)
        module_list.append(entry)

    total_score = 0.0
    if module_list:
        total_score = round(sum(m["score"] for m in module_list) / len(module_list), 2)

    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    report = {
        "platform": {"name": PLATFORM_NAME, "version": __version__},
        "submission": {"submissionId": uuid.uuid4().hex, "submittedAt": now},
        "user": {"employeeId": employee_id, "name": name},
        "generatedAt": now,
        "testsRun": len(tests),
        "testsFailed": len(failures),
        "failedTests": failed_ids,
        "modules": module_list,
        "totalScore": total_score,
    }

    if output_path:
        directory = os.path.dirname(os.path.abspath(output_path))
        os.makedirs(directory, exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2, ensure_ascii=False)
        report["reportPath"] = os.path.abspath(output_path)

    return report
