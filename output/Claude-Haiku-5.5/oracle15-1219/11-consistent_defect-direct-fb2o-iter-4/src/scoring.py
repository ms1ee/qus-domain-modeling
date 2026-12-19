"""Local test execution, pass-rate scoring and report archiving."""

import importlib.util
import io
import json
import unittest
from datetime import datetime
from pathlib import Path
import re

ROOT_DIR = Path(__file__).resolve().parent.parent
TESTS_DIR = ROOT_DIR / "tests"
REPORTS_DIR = ROOT_DIR / "reports"


def discover_test_files(tests_dir=TESTS_DIR):
    """Return sorted list of test files matching ``test_*.py``."""
    tests_dir = Path(tests_dir)
    if not tests_dir.is_dir():
        return []
    return sorted(tests_dir.glob("test_*.py"))


def module_name_of(path):
    """Map ``test_comparator.py`` to the module name ``comparator``."""
    stem = Path(path).stem
    return stem[len("test_"):] if stem.startswith("test_") else stem


def run_module_tests(path):
    """Run the unit tests of one test file and return a result dictionary."""
    path = Path(path)
    result_info = {
        "module": module_name_of(path),
        "file": path.name,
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
        spec = importlib.util.spec_from_file_location(f"_tests_{path.stem}", str(path))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        loader = unittest.TestLoader()
        suite = loader.loadTestsFromModule(module)
    except Exception as exc:  # module failed to import
        result_info["total"] = 1
        result_info["errors"] = 1
        result_info["load_error"] = f"{type(exc).__name__}: {exc}"
        return result_info

    stream = io.StringIO()
    runner = unittest.TextTestRunner(stream=stream, verbosity=0)
    outcome = runner.run(suite)

    total = outcome.testsRun
    failed = len(outcome.failures)
    errors = len(outcome.errors)
    skipped = len(outcome.skipped)
    passed = max(total - failed - errors - skipped, 0)

    result_info.update(
        total=total,
        passed=passed,
        failed=failed,
        errors=errors,
        skipped=skipped,
        pass_rate=(passed / total) if total else 0.0,
    )
    result_info["score"] = round(result_info["pass_rate"] * 100, 2)
    return result_info


def evaluate(tests_dir=TESTS_DIR):
    """Run every test module and return a list of per-module results."""
    return [run_module_tests(path) for path in discover_test_files(tests_dir)]


def compute_total_score(results):
    """Total score is the mean of module scores (0-100), each module weighted equally."""
    if not results:
        return 0.0
    return round(sum(r["score"] for r in results) / len(results), 2)


def format_table(results, total_score):
    """Build a human-readable score table."""
    lines = []
    header = f"{'Module':<24}{'Total':>8}{'Passed':>8}{'Failed':>8}{'Errors':>8}{'Score':>10}"
    lines.append(header)
    lines.append("-" * len(header))
    for r in results:
        lines.append(
            f"{r['module']:<24}{r['total']:>8}{r['passed']:>8}"
            f"{r['failed']:>8}{r['errors']:>8}{r['score']:>10.2f}"
        )
        if r["load_error"]:
            lines.append(f"    load error: {r['load_error']}")
    lines.append("-" * len(header))
    lines.append(f"{'TOTAL SCORE':<24}{'':>8}{'':>8}{'':>8}{'':>8}{total_score:>10.2f}")
    return "\n".join(lines)


def build_report(results, total_score, user_id=None, name=None):
    """Create a serializable report dictionary."""
    return {
        "user_id": user_id,
        "name": name,
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "modules": results,
        "total_score": total_score,
    }


def _safe(text):
    return re.sub(r"[^A-Za-z0-9_-]", "_", text) if text else "anonymous"


def save_report(report, reports_dir=REPORTS_DIR):
    """Write the report as JSON into ``reports_dir`` and return the file path."""
    reports_dir = Path(reports_dir)
    reports_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"score_{_safe(report.get('user_id'))}_{stamp}.json"
    path = reports_dir / filename
    with path.open("w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2, ensure_ascii=False)
    return path


def run_scoring(user_id=None, name=None, tests_dir=TESTS_DIR, reports_dir=REPORTS_DIR):
    """Run the full scoring pipeline and return (report, saved_path, table_text)."""
    results = evaluate(tests_dir)
    total = compute_total_score(results)
    report = build_report(results, total, user_id=user_id, name=name)
    saved = save_report(report, reports_dir)
    return report, saved, format_table(results, total)
