"""Local scoring: runs unit tests per functional module and produces score reports."""

import io
import json
import re
import sys
import unittest
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = PROJECT_ROOT / "src"
TESTS_DIR = PROJECT_ROOT / "tests"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "reports"

FUNCTIONAL_MODULES: List[Dict[str, str]] = [
    {"moduleId": "M1", "name": "Numeric Comparator", "function": "compare_numbers",
     "testFile": "test_compare_numbers.py"},
    {"moduleId": "M2", "name": "Conditional Filter", "function": "filter_data",
     "testFile": "test_filter_data.py"},
    {"moduleId": "M3", "name": "Dynamic Adder Generator", "function": "create_adder",
     "testFile": "test_create_adder.py"},
    {"moduleId": "M4", "name": "Unique List Extractor", "function": "extract_unique",
     "testFile": "test_extract_unique.py"},
    {"moduleId": "M5", "name": "Recursive Replacer", "function": "recursive_replace",
     "testFile": "test_recursive_replace.py"},
    {"moduleId": "M6", "name": "Batch Mapper & Replacer", "function": "batch_map_replace",
     "testFile": "test_batch_map_replace.py"},
]


def _ensure_import_paths() -> None:
    """Make both the project root and src/ importable for the test modules."""
    for path in (str(PROJECT_ROOT), str(SRC_DIR)):
        if path not in sys.path:
            sys.path.insert(0, path)


def run_module_tests(module: Dict[str, str]) -> Dict[str, Any]:
    """Run the unit tests of a single functional module and compute its pass rate."""
    _ensure_import_paths()
    test_path = TESTS_DIR / module["testFile"]
    base = {
        "moduleId": module["moduleId"],
        "name": module["name"],
        "function": module["function"],
        "testFile": module["testFile"],
    }
    if not test_path.is_file():
        return {**base, "testsRun": 0, "passed": 0, "failed": 0,
                "passRate": 0.0, "score": 0.0, "note": "test file missing"}

    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=str(TESTS_DIR), pattern=module["testFile"],
                            top_level_dir=str(TESTS_DIR))
    stream = io.StringIO()
    result = unittest.TextTestRunner(stream=stream, verbosity=0).run(suite)

    total = result.testsRun
    failed = len(result.failures) + len(result.errors)
    passed = total - failed
    rate = (passed / total) if total else 0.0
    return {**base, "testsRun": total, "passed": passed, "failed": failed,
            "passRate": round(rate, 4), "score": round(rate * 100, 2), "note": ""}


def _safe_identifier(value: Optional[str]) -> str:
    if not value:
        return "anonymous"
    return re.sub(r"[^A-Za-z0-9_-]", "_", value)


def run_scoring(employee_id: Optional[str] = None,
                name: Optional[str] = None,
                output_dir: Optional[Path] = None,
                parameters: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Run all module tests, compute scores, archive the report as JSON and return it."""
    now = datetime.now(timezone.utc)
    module_results = [run_module_tests(module) for module in FUNCTIONAL_MODULES]

    total_tests = sum(m["testsRun"] for m in module_results)
    total_passed = sum(m["passed"] for m in module_results)
    overall_pass_rate = round(total_passed / total_tests, 4) if total_tests else 0.0
    total_score = round(sum(m["score"] for m in module_results) / len(module_results), 2)

    report_id = f"RPT-{now.strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:8]}"
    submission_id = f"SUB-{uuid.uuid4().hex[:12]}"
    report: Dict[str, Any] = {
        "reportId": report_id,
        "generatedAt": now.isoformat(),
        "totalScore": total_score,
        "testRun": {
            "runId": f"RUN-{uuid.uuid4().hex[:12]}",
            "executedAt": now.isoformat(),
            "passRate": overall_pass_rate,
            "testsRun": total_tests,
            "passed": total_passed,
        },
        "modules": module_results,
        "user": {"employeeId": employee_id or "", "name": name or ""},
        "submission": {
            "submissionId": submission_id,
            "submittedAt": now.isoformat(),
            "parameters": parameters or {},
        },
    }

    directory = Path(output_dir) if output_dir else DEFAULT_OUTPUT_DIR
    directory.mkdir(parents=True, exist_ok=True)
    file_name = f"score_{now.strftime('%Y%m%d_%H%M%S')}_{_safe_identifier(employee_id)}.json"
    report_path = directory / file_name
    report["reportPath"] = str(report_path)
    with report_path.open("w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, ensure_ascii=False)
    return report


def format_report(report: Dict[str, Any]) -> str:
    """Render a human-readable score table."""
    lines = [
        "=" * 72,
        "Local Score Report",
        "=" * 72,
        f"Report ID : {report['reportId']}",
        f"User      : {report['user']['name'] or '-'} ({report['user']['employeeId'] or '-'})",
        f"Generated : {report['generatedAt']}",
        "-" * 72,
        f"{'Module':<28}{'Tests':>7}{'Passed':>8}{'Failed':>8}{'Score':>10}",
        "-" * 72,
    ]
    for module in report["modules"]:
        label = f"{module['moduleId']} {module['name']}"
        lines.append(f"{label:<28}{module['testsRun']:>7}{module['passed']:>8}"
                     f"{module['failed']:>8}{module['score']:>10.2f}")
        if module.get("note"):
            lines.append(f"    note: {module['note']}")
    lines.append("-" * 72)
    lines.append(f"Overall pass rate : {report['testRun']['passRate'] * 100:.2f}%")
    lines.append(f"TOTAL SCORE       : {report['totalScore']:.2f} / 100")
    lines.append(f"Report saved to   : {report.get('reportPath', '-')}")
    lines.append("=" * 72)
    return "\n".join(lines)
