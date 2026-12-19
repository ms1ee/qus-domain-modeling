"""Local scoring script.

Runs the unit tests stored in the ``tests/`` directory, computes pass rates per
module and per processing function, calculates a total score and writes a JSON
score report that carries the participant's identity.
"""

import json
import os
import re
import sys
import unittest
import uuid
from datetime import datetime
from typing import Any, Dict, Iterator, Optional, Tuple

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")
DEFAULT_OUTPUT_DIR = os.path.join(PROJECT_ROOT, "results")


def build_suite(tests_dir: str = TESTS_DIR, project_root: str = PROJECT_ROOT) -> unittest.TestSuite:
    """Discover all ``test_*.py`` files under ``tests_dir``."""
    if not os.path.isdir(tests_dir):
        return unittest.TestSuite()
    if project_root not in sys.path:
        sys.path.insert(0, project_root)
    loader = unittest.TestLoader()
    return loader.discover(start_dir=tests_dir, pattern="test_*.py", top_level_dir=project_root)


def _flatten(suite: unittest.TestSuite) -> Iterator[unittest.TestCase]:
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _flatten(item)
        else:
            yield item


def _camel_to_snake(name: str) -> str:
    return re.sub(r"(?<!^)(?=[A-Z])", "_", name).lower()


def _module_name(case: unittest.TestCase) -> str:
    module = type(case).__module__.split(".")[-1]
    if module.startswith("test_"):
        module = module[len("test_"):]
    return module


def _function_name(case: unittest.TestCase) -> str:
    cls_name = type(case).__name__
    if cls_name.startswith("Test"):
        cls_name = cls_name[len("Test"):]
    return _camel_to_snake(cls_name)


def evaluate(tests_dir: str = TESTS_DIR, project_root: str = PROJECT_ROOT) -> Dict[str, Any]:
    """Run the test suite and compute pass statistics."""
    suite = build_suite(tests_dir, project_root)
    cases = list(_flatten(suite))  # collect before running (suite may release references)

    result = unittest.TestResult()
    suite.run(result)
    failed = {t.id() for t, _ in result.failures + result.errors}
    skipped = {t.id() for t, _ in result.skipped}

    modules: Dict[str, Dict[str, int]] = {}
    functions: Dict[str, Dict[str, int]] = {}
    total = 0
    passed = 0

    for case in cases:
        case_id = case.id()
        ok = case_id not in failed and case_id not in skipped
        total += 1
        if ok:
            passed += 1

        mod = modules.setdefault(_module_name(case), {"total": 0, "passed": 0})
        mod["total"] += 1
        mod["passed"] += 1 if ok else 0

        func = functions.setdefault(_function_name(case), {"total": 0, "passed": 0})
        func["total"] += 1
        func["passed"] += 1 if ok else 0

    module_stats = {
        name: {
            "total": s["total"],
            "passed": s["passed"],
            "passRate": round(s["passed"] / s["total"], 4) if s["total"] else 0.0,
        }
        for name, s in sorted(modules.items())
    }
    function_stats = {
        name: {
            "total": s["total"],
            "passed": s["passed"],
            "passRate": round(s["passed"] / s["total"], 4) if s["total"] else 0.0,
            "score": round(100.0 * s["passed"] / s["total"], 2) if s["total"] else 0.0,
        }
        for name, s in sorted(functions.items())
    }

    pass_rate = round(passed / total, 4) if total else 0.0
    if function_stats:
        total_score = round(
            sum(f["score"] for f in function_stats.values()) / len(function_stats), 2
        )
    else:
        total_score = 0.0

    return {
        "passRate": pass_rate,
        "totalScore": total_score,
        "totalTests": total,
        "passedTests": passed,
        "modules": module_stats,
        "functions": function_stats,
    }


def generate_report(
    employee_id: Optional[str] = None,
    name: Optional[str] = None,
    tests_dir: str = TESTS_DIR,
    project_root: str = PROJECT_ROOT,
) -> Dict[str, Any]:
    """Build a score report for a participant submission."""
    summary = evaluate(tests_dir, project_root)
    now = datetime.now().isoformat(timespec="seconds")
    report: Dict[str, Any] = {
        "submissionId": uuid.uuid4().hex,
        "submittedAt": now,
        "generatedAt": now,
        "participant": {
            "employeeId": employee_id or "",
            "name": name or "",
        },
    }
    report.update(summary)
    return report


def write_report(report: Dict[str, Any], output_dir: str = DEFAULT_OUTPUT_DIR) -> str:
    """Write the report as JSON and return the file path."""
    os.makedirs(output_dir, exist_ok=True)
    employee = report.get("participant", {}).get("employeeId") or "anonymous"
    safe_employee = re.sub(r"[^A-Za-z0-9_-]", "_", employee)
    filename = f"score_{safe_employee}_{report['submissionId'][:8]}.json"
    path = os.path.join(output_dir, filename)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2, ensure_ascii=False)
    return path


def format_report(report: Dict[str, Any]) -> str:
    """Render a human-readable summary of a score report."""
    participant = report.get("participant", {})
    lines = [
        "=" * 60,
        "Score Report",
        "=" * 60,
        f"Submission ID : {report.get('submissionId', '')}",
        f"Employee ID   : {participant.get('employeeId', '') or '-'}",
        f"Name          : {participant.get('name', '') or '-'}",
        f"Generated at  : {report.get('generatedAt', '')}",
        "-" * 60,
        "Module pass rates:",
    ]
    for name, stats in report.get("modules", {}).items():
        lines.append(
            f"  {name:<20} {stats['passed']}/{stats['total']}  "
            f"pass rate {stats['passRate'] * 100:6.2f}%"
        )
    lines.append("-" * 60)
    lines.append("Function scores:")
    for name, stats in report.get("functions", {}).items():
        lines.append(
            f"  {name:<24} {stats['passed']}/{stats['total']}  score {stats['score']:6.2f}"
        )
    lines.append("-" * 60)
    lines.append(
        f"Tests passed  : {report.get('passedTests', 0)}/{report.get('totalTests', 0)}"
    )
    lines.append(f"Pass rate     : {report.get('passRate', 0.0) * 100:.2f}%")
    lines.append(f"Total score   : {report.get('totalScore', 0.0):.2f} / 100")
    lines.append("=" * 60)
    return "\n".join(lines)


def run_scoring(
    employee_id: Optional[str] = None,
    name: Optional[str] = None,
    output_dir: str = DEFAULT_OUTPUT_DIR,
    tests_dir: str = TESTS_DIR,
    project_root: str = PROJECT_ROOT,
) -> Tuple[Dict[str, Any], str]:
    """Generate, write and return the score report together with its file path."""
    report = generate_report(employee_id, name, tests_dir, project_root)
    path = write_report(report, output_dir)
    return report, path


if __name__ == "__main__":
    report, path = run_scoring()
    print(format_report(report))
    print(f"Report saved to: {path}")
