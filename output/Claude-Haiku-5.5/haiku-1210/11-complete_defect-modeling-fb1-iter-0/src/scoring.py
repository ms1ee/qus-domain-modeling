"""Local scoring script.

Runs the unit tests of each data processing module, computes per-module pass
rates and scores, aggregates a total score, and writes/prints a report.

Usage:
    python -m src.scoring [--employee-id ID] [--name NAME]
                          [--format text|json] [--output-dir DIR] [--no-write]
"""

from __future__ import annotations

import argparse
import io
import json
import re
import sys
import unittest
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src import EXECUTION_ENVIRONMENT, PLATFORM_NAME, PLATFORM_VERSION  # noqa: E402

TESTS_DIR = PROJECT_ROOT / "tests"
REPORTS_DIR = PROJECT_ROOT / "reports"

MODULE_CATALOG: Dict[str, Dict[str, str]] = {
    "utils": {
        "description": "Data processing functions (comparison, filtering, adders, "
                       "unique extraction, recursive and batch replacement)",
        "test_pattern": "test_utils*.py",
    },
}


def make_identity_mark(employee_id: Optional[str], name: Optional[str]) -> str:
    """Build a filesystem-safe identity mark from employee id and name."""
    parts = [p for p in (employee_id, name) if p and p.strip()]
    if not parts:
        return "anonymous"
    raw = "_".join(p.strip() for p in parts)
    return re.sub(r"[^A-Za-z0-9_\-]+", "_", raw)


def run_module_tests(module_name: str, tests_dir: Path = TESTS_DIR) -> Dict[str, Any]:
    """Run the tests of one module and return its metrics."""
    if module_name not in MODULE_CATALOG:
        raise KeyError(f"Unknown module: {module_name}")
    pattern = MODULE_CATALOG[module_name]["test_pattern"]
    loader = unittest.TestLoader()
    if tests_dir.is_dir():
        suite = loader.discover(start_dir=str(tests_dir), pattern=pattern)
    else:
        suite = unittest.TestSuite()

    stream = io.StringIO()
    runner = unittest.TextTestRunner(stream=stream, verbosity=0)
    result = runner.run(suite)

    tests_run = result.testsRun
    failures = len(result.failures)
    errors = len(result.errors)
    skipped = len(result.skipped)
    passed = max(tests_run - failures - errors - skipped, 0)
    pass_rate = (passed / tests_run) if tests_run else 0.0
    score = round(pass_rate * 100.0, 2)
    return {
        "module": module_name,
        "description": MODULE_CATALOG[module_name]["description"],
        "testsRun": tests_run,
        "passed": passed,
        "failed": failures,
        "errors": errors,
        "skipped": skipped,
        "passRate": round(pass_rate, 4),
        "score": score,
        "details": stream.getvalue(),
    }


def compute_total_score(module_results: List[Dict[str, Any]]) -> float:
    """Average of module scores (each module weighted equally)."""
    if not module_results:
        return 0.0
    return round(sum(m["score"] for m in module_results) / len(module_results), 2)


def build_report(
    employee_id: Optional[str] = None,
    name: Optional[str] = None,
    output_format: str = "text",
    modules: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Run scoring for the selected modules and build the report dictionary."""
    if output_format not in ("text", "json"):
        raise ValueError("output_format must be 'text' or 'json'")
    selected = modules or list(MODULE_CATALOG.keys())
    module_results = [run_module_tests(m) for m in selected]
    developer = None
    if employee_id or name:
        developer = {"employeeId": employee_id or "", "name": name or "", "role": "Developer"}
    return {
        "platform": {
            "name": PLATFORM_NAME,
            "version": PLATFORM_VERSION,
            "executionEnvironment": EXECUTION_ENVIRONMENT,
        },
        "developer": developer,
        "identityMark": make_identity_mark(employee_id, name),
        "submittedAt": datetime.now().isoformat(timespec="seconds"),
        "modules": module_results,
        "totalScore": compute_total_score(module_results),
        "outputFormat": output_format,
    }


def format_text(report: Dict[str, Any]) -> str:
    """Render the report as a human-readable text table."""
    lines = [
        f"{report['platform']['name']} v{report['platform']['version']} - Score Report",
        f"Identity : {report['identityMark']}",
        f"Submitted: {report['submittedAt']}",
        "",
        f"{'Module':<12}{'Tests':>8}{'Passed':>8}{'Failed':>8}{'Errors':>8}"
        f"{'Skipped':>9}{'PassRate':>10}{'Score':>9}",
        "-" * 72,
    ]
    for m in report["modules"]:
        lines.append(
            f"{m['module']:<12}{m['testsRun']:>8}{m['passed']:>8}{m['failed']:>8}"
            f"{m['errors']:>8}{m['skipped']:>9}{m['passRate'] * 100:>9.2f}%{m['score']:>9.2f}"
        )
    lines.append("-" * 72)
    lines.append(f"Total score: {report['totalScore']:.2f} / 100")
    return "\n".join(lines)


def write_report(report: Dict[str, Any], output_dir: Path = REPORTS_DIR) -> Path:
    """Write the report as JSON into output_dir and return the file path."""
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = output_dir / f"score_{report['identityMark']}_{stamp}.json"
    serializable = {k: v for k, v in report.items()}
    serializable["modules"] = [
        {k: v for k, v in m.items() if k != "details"} for m in report["modules"]
    ]
    path.write_text(json.dumps(serializable, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Local scoring script for the data processing platform.")
    parser.add_argument("--employee-id", default=None, help="Employee ID of the submitter")
    parser.add_argument("--name", default=None, help="Name of the submitter")
    parser.add_argument("--format", dest="output_format", choices=["text", "json"], default="text",
                        help="Console output format (default: text)")
    parser.add_argument("--output-dir", default=str(REPORTS_DIR), help="Directory for report files")
    parser.add_argument("--no-write", action="store_true", help="Do not write a report file")
    args = parser.parse_args(argv)

    report = build_report(args.employee_id, args.name, args.output_format)
    if args.output_format == "json":
        printable = dict(report)
        printable["modules"] = [{k: v for k, v in m.items() if k != "details"} for m in report["modules"]]
        print(json.dumps(printable, indent=2, ensure_ascii=False))
    else:
        print(format_text(report))

    if not args.no_write:
        path = write_report(report, Path(args.output_dir))
        print(f"\nReport written to: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
