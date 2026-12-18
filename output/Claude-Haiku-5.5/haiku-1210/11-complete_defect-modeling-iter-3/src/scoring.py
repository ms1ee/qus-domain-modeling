"""Local scoring script.

Runs the unit tests in the ``tests/`` directory, groups the outcomes by
data processing module, computes pass rates and scores, and saves a JSON
score report that can be archived together with the submitter identity.
"""

import contextlib
import io
import json
import re
import sys
import unittest
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Dict, Iterator, List, Optional, Tuple

SRC_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SRC_DIR.parent
TESTS_DIR = PROJECT_ROOT / "tests"
DEFAULT_REPORT_DIR = PROJECT_ROOT / "reports"

MODULES = (
    "compare_numbers",
    "filter_data",
    "create_adder",
    "extract_unique",
    "recursive_replace",
    "batch_map_replace",
)
TOTAL_SCORE = 100.0


@dataclass
class TestOutcome:
    """Result of a single unit test."""

    test_id: str
    module: Optional[str]
    passed: bool
    message: str = ""


def _ensure_import_paths() -> None:
    """Make both the project root and src/ importable for the tests."""
    for path in (PROJECT_ROOT, SRC_DIR):
        text = str(path)
        if text not in sys.path:
            sys.path.insert(0, text)


def _flatten(suite: unittest.TestSuite) -> Iterator[unittest.TestCase]:
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _flatten(item)
        else:
            yield item


def _module_for(test_id: str) -> Optional[str]:
    """Map a test id to the module whose name appears in the test method name."""
    method = test_id.rsplit(".", 1)[-1]
    for module in MODULES:
        if module in method:
            return module
    return None


def run_tests(tests_dir: Path = TESTS_DIR) -> List[TestOutcome]:
    """Discover and run all tests in tests_dir, returning one outcome per test."""
    _ensure_import_paths()
    if not tests_dir.is_dir():
        return []

    loader = unittest.TestLoader()
    suite = loader.discover(
        start_dir=str(tests_dir),
        pattern="test_*.py",
        top_level_dir=str(tests_dir),
    )

    outcomes: List[TestOutcome] = []
    for test in _flatten(suite):
        result = unittest.TestResult()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            test.run(result)
        passed = result.wasSuccessful() and not result.skipped
        message = ""
        problems = list(result.errors) + list(result.failures) + list(result.skipped)
        if problems:
            _, detail = problems[0]
            lines = detail.strip().splitlines()
            message = lines[-1] if lines else ""
        test_id = test.id()
        outcomes.append(TestOutcome(test_id, _module_for(test_id), passed, message))
    return outcomes


def compute_report(
    outcomes: List[TestOutcome],
    submitter: Optional[Dict[str, Optional[str]]] = None,
    generated_at: Optional[datetime] = None,
) -> dict:
    """Build the score report from test outcomes.

    Each module receives an equal share of TOTAL_SCORE, multiplied by its pass rate.
    """
    generated_at = generated_at or datetime.now()
    share = TOTAL_SCORE / len(MODULES)
    modules = []
    total = 0.0
    for module in MODULES:
        related = [o for o in outcomes if o.module == module]
        total_count = len(related)
        passed_count = sum(1 for o in related if o.passed)
        pass_rate = passed_count / total_count if total_count else 0.0
        score = round(pass_rate * share, 2)
        total += score
        modules.append({
            "moduleId": module,
            "passedCount": passed_count,
            "totalCount": total_count,
            "passRate": round(pass_rate, 4),
            "score": score,
        })

    unassigned = [o for o in outcomes if o.module is None]
    return {
        "totalScore": round(total, 2),
        "generatedAt": generated_at.isoformat(timespec="seconds"),
        "outputFormat": "json",
        "submitter": submitter,
        "modules": modules,
        "unassignedTests": {
            "totalCount": len(unassigned),
            "passedCount": sum(1 for o in unassigned if o.passed),
        },
    }


def format_text(report: dict) -> str:
    """Render a score report as human-readable text."""
    lines = ["=" * 60, "Score Report", "=" * 60]
    submitter = report.get("submitter") or {}
    lines.append("Employee ID : {}".format(submitter.get("employeeId") or "-"))
    lines.append("Name        : {}".format(submitter.get("name") or "-"))
    lines.append("Generated at: {}".format(report["generatedAt"]))
    lines.append("-" * 60)
    lines.append("{:<22} {:>8} {:>10} {:>10}".format("Module", "Passed", "Pass rate", "Score"))
    for m in report["modules"]:
        lines.append("{:<22} {:>8} {:>10} {:>10}".format(
            m["moduleId"],
            "{}/{}".format(m["passedCount"], m["totalCount"]),
            "{:.1f}%".format(m["passRate"] * 100),
            "{:.2f}".format(m["score"]),
        ))
    lines.append("-" * 60)
    unassigned = report["unassignedTests"]
    if unassigned["totalCount"]:
        lines.append("Unassigned tests: {}/{} passed (not scored)".format(
            unassigned["passedCount"], unassigned["totalCount"]))
    lines.append("TOTAL SCORE: {:.2f} / {:.0f}".format(report["totalScore"], TOTAL_SCORE))
    lines.append("=" * 60)
    return "\n".join(lines)


def _safe_name(value: Optional[str]) -> str:
    if not value:
        return "anonymous"
    return re.sub(r"[^A-Za-z0-9_-]", "_", value)


def save_report(report: dict, report_dir: Path = DEFAULT_REPORT_DIR) -> Path:
    """Save the report as JSON in report_dir and return the file path."""
    report_dir = Path(report_dir)
    report_dir.mkdir(parents=True, exist_ok=True)
    submitter = report.get("submitter") or {}
    stamp = datetime.fromisoformat(report["generatedAt"]).strftime("%Y%m%d_%H%M%S")
    file_name = "score_report_{}_{}.json".format(_safe_name(submitter.get("employeeId")), stamp)
    path = report_dir / file_name
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def run_scoring(
    report_dir: Path = DEFAULT_REPORT_DIR,
    employee_id: Optional[str] = None,
    name: Optional[str] = None,
) -> Tuple[dict, Path, List[TestOutcome]]:
    """Run tests, compute the report, save it, and return (report, path, outcomes)."""
    submitter = None
    if employee_id or name:
        submitter = {"employeeId": employee_id, "name": name}
    outcomes = run_tests()
    report = compute_report(outcomes, submitter)
    path = save_report(report, report_dir)
    return report, path, outcomes
