"""Local scoring: runs the unit tests in tests/ and computes module pass rates
and the total score."""

import datetime
import io
import json
import sys
import unittest
from pathlib import Path

from . import PLATFORM_NAME, __version__

PROJECT_ROOT = Path(__file__).resolve().parent.parent
TESTS_DIR = PROJECT_ROOT / "tests"

# Functional modules that are scored. Key = module short name, value = description.
MODULES = {
    "utils": "Data Processing Module (src/utils.py)",
}

OUTPUT_FORMATS = ("text", "json")


def _ensure_import_paths():
    """Make the project root and tests directory importable."""
    for path in (str(PROJECT_ROOT), str(TESTS_DIR)):
        if path not in sys.path:
            sys.path.insert(0, path)


def load_suite():
    """Discover the unit tests in tests/. Returns an empty suite if none exist."""
    if not TESTS_DIR.is_dir():
        return unittest.TestSuite()
    _ensure_import_paths()
    loader = unittest.TestLoader()
    return loader.discover(str(TESTS_DIR), pattern="test*.py", top_level_dir=str(TESTS_DIR))


def _iter_cases(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _iter_cases(item)
        else:
            yield item


def _module_key(test_case):
    """Map a test case to a module short name, e.g. 'test_utils' -> 'utils'."""
    last = type(test_case).__module__.split(".")[-1]
    if last.startswith("test_"):
        last = last[len("test_"):]
    return last


def compute_scores(cases, not_passed_ids):
    """Compute per-module scores and the total score.

    Returns (module_list, total_score).
    """
    counts = {key: {"total": 0, "passed": 0} for key in MODULES}
    for case in cases:
        key = _module_key(case)
        bucket = counts.setdefault(key, {"total": 0, "passed": 0})
        bucket["total"] += 1
        if case.id() not in not_passed_ids:
            bucket["passed"] += 1

    modules = []
    for key, bucket in counts.items():
        total = bucket["total"]
        passed = bucket["passed"]
        rate = passed / total if total else 0.0
        modules.append({
            "module": key,
            "description": MODULES.get(key, key),
            "total_tests": total,
            "passed_tests": passed,
            "pass_rate": round(rate * 100, 2),
            "score": round(rate * 100, 2),
        })

    if modules:
        total_score = round(sum(m["score"] for m in modules) / len(modules), 2)
    else:
        total_score = 0.0
    return modules, total_score


def generate_report(employee_id=None, name=None):
    """Run all unit tests and build a score report dictionary."""
    started = datetime.datetime.now()
    suite = load_suite()
    cases = list(_iter_cases(suite))

    result = unittest.TestResult()
    suite.run(result)
    not_passed_ids = {
        t.id() for t, _ in (result.failures + result.errors + result.skipped)
    }

    modules, total_score = compute_scores(cases, not_passed_ids)
    total_tests = len(cases)
    passed_tests = sum(1 for c in cases if c.id() not in not_passed_ids)
    overall_rate = round(passed_tests / total_tests * 100, 2) if total_tests else 0.0
    finished = datetime.datetime.now()

    return {
        "platform": {"name": PLATFORM_NAME, "version": __version__},
        "run_id": started.strftime("%Y%m%d%H%M%S%f"),
        "submitted_by": {
            "employee_id": employee_id,
            "name": name,
        },
        "start_time": started.isoformat(timespec="seconds"),
        "end_time": finished.isoformat(timespec="seconds"),
        "generated_at": finished.isoformat(timespec="seconds"),
        "total_tests": total_tests,
        "passed_tests": passed_tests,
        "pass_rate": overall_rate,
        "modules": modules,
        "total_score": total_score,
    }


def format_text(report):
    """Render a score report as human-readable text."""
    who = report["submitted_by"]
    if who["employee_id"] or who["name"]:
        submitted = f"{who['employee_id'] or '-'} ({who['name'] or '-'})"
    else:
        submitted = "anonymous"

    lines = [
        f"Platform: {report['platform']['name']} v{report['platform']['version']}",
        f"Run ID: {report['run_id']}",
        f"Submitted by: {submitted}",
        f"Start time: {report['start_time']}",
        f"End time: {report['end_time']}",
        f"Tests: {report['passed_tests']}/{report['total_tests']} passed "
        f"({report['pass_rate']:.2f}%)",
        "Module scores:",
    ]
    for m in report["modules"]:
        lines.append(
            f"  - {m['module']}: {m['passed_tests']}/{m['total_tests']} passed, "
            f"pass rate {m['pass_rate']:.2f}%, score {m['score']:.2f} "
            f"[{m['description']}]"
        )
    lines.append(f"Total score: {report['total_score']:.2f}")
    return "\n".join(lines)


def format_json(report):
    """Render a score report as JSON text."""
    return json.dumps(report, indent=2, ensure_ascii=False)


def render(report, output_format):
    """Render a report in the requested format ('text' or 'json')."""
    if output_format not in OUTPUT_FORMATS:
        raise ValueError(f"unsupported output format: {output_format}")
    return format_json(report) if output_format == "json" else format_text(report)


def write_report(report, output_path, output_format="json"):
    """Write a rendered report to ``output_path``, creating parent directories."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render(report, output_format) + "\n", encoding="utf-8")
    return path
