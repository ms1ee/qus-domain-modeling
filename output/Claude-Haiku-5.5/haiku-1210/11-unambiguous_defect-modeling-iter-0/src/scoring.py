"""Local test runner and score reporting.

Runs the unit tests in the ``tests/`` directory, computes per-module pass
rates, derives a total score, and renders a report with submission identity.
"""

import io
import json
import os
import sys
import unittest
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone

PLATFORM_NAME = "LocalDataOps Platform"
PLATFORM_VERSION = "1.0.0"

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")

# Each module maps to the TestCase class in tests/ that verifies it.
MODULES = (
    {"moduleId": "M01", "name": "Numeric Comparator", "category": "Data Processing",
     "testClass": "TestCompareNumbers"},
    {"moduleId": "M02", "name": "Conditional Filter", "category": "Data Processing",
     "testClass": "TestFilterData"},
    {"moduleId": "M03", "name": "Dynamic Adder Generator", "category": "Data Processing",
     "testClass": "TestCreateAdder"},
    {"moduleId": "M04", "name": "Unique List Extractor", "category": "Data Processing",
     "testClass": "TestExtractUnique"},
    {"moduleId": "M05", "name": "Recursive Replacer", "category": "Data Processing",
     "testClass": "TestRecursiveReplace"},
    {"moduleId": "M06", "name": "Batch Mapper & Replacer", "category": "Data Processing",
     "testClass": "TestBatchMapReplace"},
)


@dataclass
class TestRun:
    """Outcome of running the test suite."""
    all_tests: list = field(default_factory=list)
    failed_ids: set = field(default_factory=set)
    total: int = 0
    failures: int = 0
    errors: int = 0
    output: str = ""
    success: bool = True


def _ensure_import_paths():
    for path in (SRC_DIR, PROJECT_ROOT):
        if path not in sys.path:
            sys.path.insert(0, path)


def _iter_tests(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _iter_tests(item)
        else:
            yield item


def run_tests(tests_dir=TESTS_DIR):
    """Discover and run all tests under ``tests_dir``."""
    _ensure_import_paths()
    suite = unittest.TestSuite()
    if os.path.isdir(tests_dir):
        loader = unittest.TestLoader()
        suite = loader.discover(start_dir=tests_dir, pattern="test_*.py",
                                top_level_dir=tests_dir)

    stream = io.StringIO()
    runner = unittest.TextTestRunner(stream=stream, verbosity=0)
    result = runner.run(suite)

    failed_ids = {test.id() for test, _ in result.failures + result.errors}
    all_tests = list(_iter_tests(suite))
    return TestRun(
        all_tests=all_tests,
        failed_ids=failed_ids,
        total=result.testsRun,
        failures=len(result.failures),
        errors=len(result.errors),
        output=stream.getvalue(),
        success=result.wasSuccessful() and len(all_tests) > 0,
    )


def compute_module_scores(test_run):
    """Compute per-module pass counts, pass rates and scores."""
    scores = []
    for module in MODULES:
        related = [t for t in test_run.all_tests
                   if t.__class__.__name__ == module["testClass"]]
        total = len(related)
        passed = sum(1 for t in related if t.id() not in test_run.failed_ids)
        rate = passed / total if total else 0.0
        scores.append({
            "moduleId": module["moduleId"],
            "name": module["name"],
            "category": module["category"],
            "total": total,
            "passed": passed,
            "passRate": round(rate, 4),
            "score": round(rate * 100, 2),
        })
    return scores


def compute_total_score(module_scores):
    """Total score on a 0-100 scale: mean of module scores."""
    if not module_scores:
        return 0.0
    return round(sum(m["score"] for m in module_scores) / len(module_scores), 2)


def build_report(test_run, employee_id=None, name=None, command=None):
    """Build a score report dictionary for a submission."""
    now = datetime.now(timezone.utc).isoformat()
    module_scores = compute_module_scores(test_run)
    total_tests = sum(m["total"] for m in module_scores)
    passed_tests = sum(m["passed"] for m in module_scores)
    return {
        "platform": {"name": PLATFORM_NAME, "version": PLATFORM_VERSION},
        "submission": {
            "submissionId": uuid.uuid4().hex,
            "submittedAt": now,
            "command": command if command is not None else " ".join(sys.argv),
        },
        "user": {"employeeId": employee_id, "name": name},
        "modules": module_scores,
        "totalTests": total_tests,
        "passedTests": passed_tests,
        "totalScore": compute_total_score(module_scores),
        "generatedAt": now,
        "format": "text",
    }


def render_text(report):
    """Render a score report as human-readable text."""
    user = report["user"]
    sub = report["submission"]
    lines = [
        f"{report['platform']['name']} v{report['platform']['version']} - Score Report",
        "=" * 72,
        f"Submission ID : {sub['submissionId']}",
        f"Submitted At  : {sub['submittedAt']}",
        f"Employee ID   : {user['employeeId'] or 'N/A'}",
        f"Name          : {user['name'] or 'N/A'}",
        f"Command       : {sub['command']}",
        "-" * 72,
        f"{'ID':<5}{'Module':<28}{'Passed/Total':<15}{'Pass Rate':<12}{'Score':>8}",
        "-" * 72,
    ]
    for m in report["modules"]:
        lines.append(
            f"{m['moduleId']:<5}{m['name']:<28}"
            f"{str(m['passed']) + '/' + str(m['total']):<15}"
            f"{m['passRate'] * 100:>10.2f}%"
            f"{m['score']:>8.2f}"
        )
    lines.append("-" * 72)
    lines.append(f"Total Tests   : {report['passedTests']}/{report['totalTests']} passed")
    lines.append(f"Total Score   : {report['totalScore']:.2f} / 100")
    lines.append(f"Generated At  : {report['generatedAt']}")
    return "\n".join(lines)


def render_json(report):
    """Render a score report as JSON."""
    return json.dumps(report, indent=2, ensure_ascii=False)


def render_report(report, fmt="text"):
    """Render a report in the requested format ('text' or 'json')."""
    if fmt == "json":
        report = dict(report, format="json")
        return render_json(report)
    report = dict(report, format="text")
    return render_text(report)
