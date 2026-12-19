"""Local scoring: runs unit tests per module and computes pass rates and scores."""

import json
import re
import sys
import unittest
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Union

PROJECT_ROOT = Path(__file__).resolve().parent.parent
TESTS_DIR = PROJECT_ROOT / "tests"
REPORTS_DIR = PROJECT_ROOT / "reports"

# Functional modules to score. Each module's tests live in tests/test_<module>.py
MODULES = ("utils",)

_RATE_QUANT = Decimal("0.0001")
_SCORE_QUANT = Decimal("0.01")


def ensure_import_path() -> None:
    """Make the project root (for 'src') and tests directory importable."""
    for path in (PROJECT_ROOT, TESTS_DIR):
        if str(path) not in sys.path:
            sys.path.insert(0, str(path))


def _flatten(suite: unittest.TestSuite) -> Iterator[unittest.TestCase]:
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _flatten(item)
        else:
            yield item


def run_module_tests(module: str, tests_dir: Union[str, Path] = TESTS_DIR) -> Dict[str, Any]:
    """Run tests/test_<module>.py silently and compute the module score.

    Returns a dict with keys: module, totalTests, passedTests, passRate
    (Decimal), score (Decimal, 0-100) and tests (list of per-test results).
    """
    tests_dir = Path(tests_dir)
    ensure_import_path()

    if tests_dir.is_dir():
        loader = unittest.TestLoader()
        suite = loader.discover(
            start_dir=str(tests_dir),
            pattern=f"test_{module}.py",
            top_level_dir=str(tests_dir),
        )
    else:
        suite = unittest.TestSuite()

    test_cases = list(_flatten(suite))
    result = unittest.TestResult()
    suite.run(result)

    failed_ids = {t.id() for t, _ in result.failures + result.errors}
    skipped_ids = {t.id() for t, _ in result.skipped}

    tests: List[Dict[str, Any]] = []
    passed_count = 0
    for case in test_cases:
        case_id = case.id()
        passed = case_id not in failed_ids and case_id not in skipped_ids
        if passed:
            passed_count += 1
        tests.append({"name": case_id, "passed": passed})

    total = len(test_cases)
    if total:
        pass_rate = (Decimal(passed_count) / Decimal(total)).quantize(_RATE_QUANT, ROUND_HALF_UP)
    else:
        pass_rate = Decimal("0").quantize(_RATE_QUANT)
    score = (pass_rate * Decimal(100)).quantize(_SCORE_QUANT, ROUND_HALF_UP)

    return {
        "module": module,
        "totalTests": total,
        "passedTests": passed_count,
        "passRate": pass_rate,
        "score": score,
        "tests": tests,
    }


def generate_score_report(
    employee_id: str,
    name: str,
    tests_dir: Union[str, Path] = TESTS_DIR,
) -> Dict[str, Any]:
    """Build a full score report for all modules and the total score."""
    module_results = [run_module_tests(module, tests_dir) for module in MODULES]

    if module_results:
        total_score = (
            sum((m["score"] for m in module_results), Decimal("0"))
            / Decimal(len(module_results))
        ).quantize(_SCORE_QUANT, ROUND_HALF_UP)
    else:
        total_score = Decimal("0").quantize(_SCORE_QUANT)

    modules_out = []
    for m in module_results:
        modules_out.append({
            "module": m["module"],
            "totalTests": m["totalTests"],
            "passedTests": m["passedTests"],
            "passRate": str(m["passRate"]),
            "score": str(m["score"]),
            "tests": m["tests"],
        })

    return {
        "employeeId": employee_id,
        "name": name,
        "generatedAt": datetime.now().isoformat(timespec="seconds"),
        "totalScore": str(total_score),
        "modules": modules_out,
    }


def format_report(report: Dict[str, Any]) -> str:
    """Render a score report as human-readable text."""
    lines = [
        "=" * 60,
        "Score Report",
        "=" * 60,
        f"Employee ID : {report['employeeId']}",
        f"Name        : {report['name']}",
        f"Generated at: {report['generatedAt']}",
        "-" * 60,
        f"{'Module':<16}{'Passed':>10}{'Total':>10}{'Pass Rate':>14}{'Score':>10}",
    ]
    for m in report["modules"]:
        rate_pct = Decimal(m["passRate"]) * 100
        lines.append(
            f"{m['module']:<16}{m['passedTests']:>10}{m['totalTests']:>10}"
            f"{str(rate_pct.quantize(Decimal('0.01'), ROUND_HALF_UP)) + '%':>14}"
            f"{m['score']:>10}"
        )
    if not report["modules"]:
        lines.append("No modules to score.")
    lines.append("-" * 60)
    lines.append(f"Total score : {report['totalScore']} / 100")
    lines.append("=" * 60)
    return "\n".join(lines)


def _safe_name(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9_\-]", "_", value) or "anonymous"


def default_report_path(employee_id: str) -> Path:
    """Default archive location: reports/score_<employeeId>_<timestamp>.json"""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return REPORTS_DIR / f"score_{_safe_name(employee_id)}_{timestamp}.json"


def save_report(report: Dict[str, Any], path: Union[str, Path]) -> Path:
    """Write the report as JSON, creating parent directories as needed."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2, ensure_ascii=False)
    return path
