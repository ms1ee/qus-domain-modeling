"""Local scoring script: runs unit tests and produces score reports.

Each test module ``tests/test_<module>.py`` contributes to the ProcessingModule
``<module>``. Module pass rate = passed tests / total tests; module score =
pass rate * 100; total score = mean of module scores.
"""

import datetime as dt
import json
import os
import sys
import unittest
import uuid
from typing import Dict, List, Tuple

PLATFORM_NAME = "LocalDataProcessingPlatform"
PLATFORM_VERSION = "1.0.0"

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(SRC_DIR)
TESTS_DIR = os.path.join(ROOT_DIR, "tests")
REPORTS_DIR = os.path.join(ROOT_DIR, "reports")

KNOWN_MODULES = {
    "utils": "Data processing module (compare, filter, adder, unique, replace, mapping)",
}


def ensure_import_paths() -> None:
    """Make ``src/`` and ``tests/`` importable."""
    for path in (SRC_DIR, TESTS_DIR):
        if path not in sys.path:
            sys.path.insert(0, path)


def discover_tests() -> unittest.TestSuite:
    """Discover all tests under the tests/ directory."""
    ensure_import_paths()
    if not os.path.isdir(TESTS_DIR):
        return unittest.TestSuite()
    loader = unittest.TestLoader()
    return loader.discover(start_dir=TESTS_DIR, pattern="test_*.py", top_level_dir=TESTS_DIR)


def run_test_suite(verbosity: int = 2) -> bool:
    """Run all tests with a text runner. Returns True if everything passed."""
    suite = discover_tests()
    if suite.countTestCases() == 0:
        print("No tests found in", TESTS_DIR)
        return True
    runner = unittest.TextTestRunner(verbosity=verbosity)
    result = runner.run(suite)
    return result.wasSuccessful()


def _flatten(suite) -> List[unittest.TestCase]:
    tests: List[unittest.TestCase] = []
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            tests.extend(_flatten(item))
        else:
            tests.append(item)
    return tests


def _module_id(test: unittest.TestCase) -> str:
    """Map a test case to its ProcessingModule id."""
    if type(test).__name__ == "_FailedTest":
        # Import failures carry the module name as the test method name.
        module_name = str(getattr(test, "_testMethodName", "unknown"))
    else:
        module_name = type(test).__module__
    module_name = module_name.rsplit(".", 1)[-1]
    if module_name.startswith("test_"):
        module_name = module_name[len("test_"):]
    return module_name


def collect_results() -> Dict[str, Tuple[int, int]]:
    """Run each test individually and count (total, passed) per module."""
    counts: Dict[str, List[int]] = {}
    for test in _flatten(discover_tests()):
        module = _module_id(test)
        result = unittest.TestResult()
        test.run(result)
        passed = result.wasSuccessful() and not result.skipped
        entry = counts.setdefault(module, [0, 0])
        entry[0] += 1
        if passed:
            entry[1] += 1
    return {m: (v[0], v[1]) for m, v in counts.items()}


def build_report(employee_id: str, name: str) -> dict:
    """Build a score report dictionary for the given user identity."""
    counts = collect_results()
    module_ids = sorted(set(KNOWN_MODULES) | set(counts))

    modules = []
    for module_id in module_ids:
        total, passed = counts.get(module_id, (0, 0))
        pass_rate = passed / total if total else 0.0
        modules.append({
            "moduleId": module_id,
            "description": KNOWN_MODULES.get(module_id, ""),
            "totalTests": total,
            "passedTests": passed,
            "passRate": round(pass_rate, 4),
            "score": round(pass_rate * 100, 2),
        })

    total_tests = sum(m["totalTests"] for m in modules)
    total_passed = sum(m["passedTests"] for m in modules)
    overall_rate = total_passed / total_tests if total_tests else 0.0
    total_score = (sum(m["score"] for m in modules) / len(modules)) if modules else 0.0

    now = dt.datetime.now(dt.timezone.utc)
    return {
        "platform": {"name": PLATFORM_NAME, "version": PLATFORM_VERSION},
        "submission": {
            "submissionId": uuid.uuid4().hex,
            "submittedAt": now.isoformat(),
        },
        "userIdentity": {"employeeId": employee_id, "name": name},
        "generatedAt": now.isoformat(),
        "totalScore": round(total_score, 2),
        "overallPassRate": round(overall_rate, 4),
        "modules": modules,
    }


def save_report(report: dict) -> str:
    """Archive the report as JSON under reports/ and return its path."""
    os.makedirs(REPORTS_DIR, exist_ok=True)
    filename = f"score_{report['submission']['submissionId']}.json"
    path = os.path.join(REPORTS_DIR, filename)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2, ensure_ascii=False)
    return path


def format_report(report: dict) -> str:
    """Render a score report as human-readable text."""
    lines = [
        f"Platform: {report['platform']['name']} v{report['platform']['version']}",
        f"User: {report['userIdentity']['name']} (ID: {report['userIdentity']['employeeId']})",
        f"Submission: {report['submission']['submissionId']}",
        f"Generated at: {report['generatedAt']}",
        "",
        f"{'Module':<16}{'Passed':>8}{'Total':>8}{'Pass Rate':>12}{'Score':>10}",
    ]
    for m in report["modules"]:
        lines.append(
            f"{m['moduleId']:<16}{m['passedTests']:>8}{m['totalTests']:>8}"
            f"{m['passRate'] * 100:>11.2f}%{m['score']:>10.2f}"
        )
    lines.append("")
    lines.append(f"Overall pass rate: {report['overallPassRate'] * 100:.2f}%")
    lines.append(f"Total score: {report['totalScore']:.2f} / 100")
    return "\n".join(lines)


def run_scoring(employee_id: str, name: str) -> Tuple[dict, str]:
    """Generate, archive, and return (report, report_path)."""
    report = build_report(employee_id, name)
    path = save_report(report)
    return report, path
