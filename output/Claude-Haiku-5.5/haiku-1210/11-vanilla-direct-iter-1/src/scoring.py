"""Local scoring: runs unit tests per module and computes pass rates and scores."""

import datetime
import io
import json
import re
import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
TESTS_DIR = PROJECT_ROOT / "tests"
REPORTS_DIR = PROJECT_ROOT / "reports"

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def discover_test_files(tests_dir=TESTS_DIR):
    """Return a sorted list of test file names (test_*.py) in ``tests_dir``."""
    tests_dir = Path(tests_dir)
    if not tests_dir.is_dir():
        return []
    return sorted(p.name for p in tests_dir.glob("test_*.py") if p.is_file())


def _module_name_from_file(filename):
    """Map 'test_utils.py' to 'utils'."""
    stem = Path(filename).stem
    return stem[len("test_"):] if stem.startswith("test_") else stem


def score_module(filename, tests_dir=TESTS_DIR):
    """Run the tests in a single test file and return a result dictionary."""
    tests_dir = Path(tests_dir)
    result_info = {
        "module": _module_name_from_file(filename),
        "file": filename,
        "total": 0,
        "passed": 0,
        "failed": 0,
        "errors": 0,
        "skipped": 0,
        "pass_rate": 0.0,
        "score": 0.0,
        "load_error": None,
    }
    try:
        suite = unittest.defaultTestLoader.discover(
            start_dir=str(tests_dir),
            pattern=filename,
            top_level_dir=str(tests_dir),
        )
    except Exception as exc:  # loading problems count as zero score
        result_info["load_error"] = f"{type(exc).__name__}: {exc}"
        return result_info

    test_result = unittest.TestResult()
    try:
        suite.run(test_result)
    except Exception as exc:
        result_info["load_error"] = f"{type(exc).__name__}: {exc}"
        return result_info

    total = test_result.testsRun
    failed = len(test_result.failures)
    errors = len(test_result.errors)
    skipped = len(test_result.skipped)
    passed = max(total - failed - errors - skipped, 0)
    pass_rate = (passed / total) if total else 0.0

    result_info.update({
        "total": total,
        "passed": passed,
        "failed": failed,
        "errors": errors,
        "skipped": skipped,
        "pass_rate": round(pass_rate, 4),
        "score": round(pass_rate * 100, 2),
    })
    return result_info


def compute_scores(tests_dir=TESTS_DIR):
    """Run every test module and compute per-module scores and the total score.

    The total score is the mean of the module scores (each module weighs equally).
    """
    files = discover_test_files(tests_dir)
    modules = [score_module(f, tests_dir) for f in files]
    if modules:
        total_score = round(sum(m["score"] for m in modules) / len(modules), 2)
    else:
        total_score = 0.0
    all_total = sum(m["total"] for m in modules)
    all_passed = sum(m["passed"] for m in modules)
    return {
        "modules": modules,
        "total_tests": all_total,
        "passed_tests": all_passed,
        "total_score": total_score,
    }


def format_report(result, identity=None):
    """Return a human-readable report string."""
    lines = []
    lines.append("=" * 64)
    lines.append("Local Score Report")
    if identity:
        lines.append(f"Employee ID : {identity.get('id') or '-'}")
        lines.append(f"Name        : {identity.get('name') or '-'}")
    lines.append(f"Generated   : {datetime.datetime.now().isoformat(timespec='seconds')}")
    lines.append("=" * 64)
    header = f"{'Module':<20}{'Total':>8}{'Passed':>8}{'Failed':>8}{'Errors':>8}{'Score':>10}"
    lines.append(header)
    lines.append("-" * len(header))
    for m in result["modules"]:
        lines.append(
            f"{m['module']:<20}{m['total']:>8}{m['passed']:>8}"
            f"{m['failed']:>8}{m['errors']:>8}{m['score']:>10.2f}"
        )
        if m["load_error"]:
            lines.append(f"  ! load error: {m['load_error']}")
    if not result["modules"]:
        lines.append("No test modules found.")
    lines.append("-" * len(header))
    lines.append(f"Tests passed: {result['passed_tests']} / {result['total_tests']}")
    lines.append(f"TOTAL SCORE : {result['total_score']:.2f} / 100")
    lines.append("=" * 64)
    return "\n".join(lines)


def _safe_part(text):
    return re.sub(r"[^A-Za-z0-9_-]+", "_", text).strip("_") or "anonymous"


def save_report(result, identity=None, reports_dir=REPORTS_DIR):
    """Archive the score result as JSON in ``reports_dir``. Returns the file path."""
    reports_dir = Path(reports_dir)
    reports_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    ident = identity or {}
    name = f"{_safe_part(str(ident.get('id') or 'anonymous'))}_" \
           f"{_safe_part(str(ident.get('name') or 'anonymous'))}_{stamp}.json"
    path = reports_dir / name
    payload = dict(result)
    payload["identity"] = {"id": ident.get("id"), "name": ident.get("name")}
    payload["generated_at"] = datetime.datetime.now().isoformat(timespec="seconds")
    with path.open("w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)
    return path


def run_scoring(identity=None, tests_dir=TESTS_DIR, reports_dir=REPORTS_DIR, save=True):
    """Compute scores, print the report, optionally archive it. Returns the result dict."""
    result = compute_scores(tests_dir)
    print(format_report(result, identity))
    if save:
        path = save_report(result, identity, reports_dir)
        print(f"Report archived to: {path}")
    return result


if __name__ == "__main__":
    run_scoring()
