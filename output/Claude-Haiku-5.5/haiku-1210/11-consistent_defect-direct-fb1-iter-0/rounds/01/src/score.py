"""Local scoring script.

Runs every unit test module under ``tests/`` separately, computes the pass
rate of each functional module, converts it to a score (0-100), and computes
the total score as the average of all module scores. The report is printed
to the console and archived as JSON under ``reports/``.
"""

import datetime
import io
import json
import re
import sys
import unittest
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SRC_DIR.parent
TESTS_DIR = PROJECT_ROOT / "tests"
REPORTS_DIR = PROJECT_ROOT / "reports"

MODULE_TITLES = {
    "utils": "Data Processing Module",
}


def _ensure_src_on_path():
    src = str(SRC_DIR)
    if src not in sys.path:
        sys.path.insert(0, src)


def _module_name_from_file(test_file):
    stem = test_file.stem
    if stem.startswith("test_"):
        return stem[len("test_"):]
    return stem


def run_module_tests(test_file):
    """Run one test file and return its counts."""
    loader = unittest.TestLoader()
    suite = loader.discover(
        start_dir=str(TESTS_DIR),
        pattern=test_file.name,
        top_level_dir=str(TESTS_DIR),
    )
    stream = io.StringIO()
    result = unittest.TextTestRunner(stream=stream, verbosity=0).run(suite)

    total = result.testsRun
    failed = len(result.failures) + len(result.errors)
    skipped = len(result.skipped)
    passed = max(total - failed - skipped, 0)
    return {
        "total": total,
        "passed": passed,
        "failed": failed,
        "skipped": skipped,
    }


def compute_report(user_id=None, user_name=None):
    """Execute all test modules and build the scoring report dictionary."""
    _ensure_src_on_path()
    test_files = sorted(TESTS_DIR.glob("test_*.py")) if TESTS_DIR.exists() else []

    modules = []
    for test_file in test_files:
        name = _module_name_from_file(test_file)
        counts = run_module_tests(test_file)
        pass_rate = counts["passed"] / counts["total"] if counts["total"] else 0.0
        modules.append({
            "module": name,
            "title": MODULE_TITLES.get(name, name),
            "total": counts["total"],
            "passed": counts["passed"],
            "failed": counts["failed"],
            "skipped": counts["skipped"],
            "pass_rate": round(pass_rate, 4),
            "score": round(100.0 * pass_rate, 2),
        })

    total_score = (
        round(sum(m["score"] for m in modules) / len(modules), 2) if modules else 0.0
    )
    return {
        "user_id": user_id or "",
        "user_name": user_name or "",
        "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
        "modules": modules,
        "total_score": total_score,
    }


def format_report(report):
    """Return a human-readable text table of the report."""
    lines = []
    lines.append("=" * 72)
    lines.append("Local Score Report")
    lines.append(f"User ID  : {report['user_id'] or '-'}")
    lines.append(f"User Name: {report['user_name'] or '-'}")
    lines.append(f"Time     : {report['timestamp']}")
    lines.append("-" * 72)
    lines.append(f"{'Module':<28}{'Total':>7}{'Passed':>8}{'Failed':>8}{'Score':>10}")
    for m in report["modules"]:
        lines.append(
            f"{m['title']:<28}{m['total']:>7}{m['passed']:>8}{m['failed']:>8}{m['score']:>10.2f}"
        )
    if not report["modules"]:
        lines.append("No test modules found.")
    lines.append("-" * 72)
    lines.append(f"Total Score: {report['total_score']:.2f} / 100")
    lines.append("=" * 72)
    return "\n".join(lines)


def save_report(report, output_dir=None):
    """Archive the report as JSON and return the file path."""
    output_dir = Path(output_dir) if output_dir else REPORTS_DIR
    output_dir.mkdir(parents=True, exist_ok=True)
    safe_id = re.sub(r"[^A-Za-z0-9_-]", "_", report["user_id"]) or "anonymous"
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    path = output_dir / f"score_{safe_id}_{stamp}.json"
    with path.open("w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
    return path


def run_scoring(user_id=None, user_name=None, output_dir=None, print_report=True):
    """Compute, print and archive the score report. Returns the report dict."""
    report = compute_report(user_id, user_name)
    if print_report:
        print(format_report(report))
    path = save_report(report, output_dir)
    if print_report:
        print(f"Report archived to: {path}")
    report["report_file"] = str(path)
    return report


if __name__ == "__main__":
    run_scoring()
