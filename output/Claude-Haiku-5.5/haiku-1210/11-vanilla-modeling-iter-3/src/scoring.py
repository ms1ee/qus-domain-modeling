"""Local scoring script.

Runs the unit tests of each module in the ``tests/`` directory, computes the
pass rate and score per module, averages them into a total score, prints a
summary and writes a JSON score report into ``reports/``.

Usage:
    python src/scoring.py [--employee-id ID] [--name NAME]
"""

import argparse
import datetime
import io
import json
import os
import sys
import unittest
from decimal import Decimal, ROUND_HALF_UP

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(SRC_DIR, os.pardir))
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")
REPORTS_DIR = os.path.join(PROJECT_ROOT, "reports")

_TWO_PLACES = Decimal("0.01")
_FOUR_PLACES = Decimal("0.0001")


def ensure_paths():
    """Make both ``src`` (for ``import utils``) and the project root importable."""
    for path in (SRC_DIR, PROJECT_ROOT):
        if path not in sys.path:
            sys.path.insert(0, path)


def discover_test_files(tests_dir=TESTS_DIR):
    """Return the sorted list of ``test_*.py`` file names in ``tests_dir``."""
    if not os.path.isdir(tests_dir):
        return []
    return sorted(
        name
        for name in os.listdir(tests_dir)
        if name.startswith("test_") and name.endswith(".py")
    )


def _module_name(file_name):
    stem = os.path.splitext(file_name)[0]
    return stem[len("test_"):] if stem.startswith("test_") else stem


def _score_test_file(file_name, tests_dir):
    """Run one test file and return its statistics as a dict."""
    ensure_paths()
    module = _module_name(file_name)
    try:
        suite = unittest.defaultTestLoader.discover(
            start_dir=tests_dir, pattern=file_name, top_level_dir=tests_dir
        )
    except Exception as exc:  # pragma: no cover - defensive
        return {
            "module": module,
            "file": file_name,
            "totalTests": 1,
            "passed": 0,
            "failed": 1,
            "skipped": 0,
            "passRate": str(Decimal("0").quantize(_FOUR_PLACES)),
            "score": str(Decimal("0").quantize(_TWO_PLACES)),
            "error": str(exc),
        }

    stream = io.StringIO()
    result = unittest.TextTestRunner(stream=stream, verbosity=0).run(suite)

    total = result.testsRun
    failed = len(result.failures) + len(result.errors)
    skipped = len(result.skipped)
    passed = max(total - failed - skipped, 0)

    if total:
        pass_rate = (Decimal(passed) / Decimal(total)).quantize(_FOUR_PLACES, ROUND_HALF_UP)
    else:
        pass_rate = Decimal("0").quantize(_FOUR_PLACES)
    score = (pass_rate * 100).quantize(_TWO_PLACES, ROUND_HALF_UP)

    return {
        "module": module,
        "file": file_name,
        "totalTests": total,
        "passed": passed,
        "failed": failed,
        "skipped": skipped,
        "passRate": str(pass_rate),
        "score": str(score),
    }


def compute_scores(tests_dir=TESTS_DIR):
    """Score every test file and return (module_entries, total_score Decimal)."""
    entries = [_score_test_file(name, tests_dir) for name in discover_test_files(tests_dir)]
    if entries:
        total = sum((Decimal(e["score"]) for e in entries), Decimal("0"))
        total = (total / len(entries)).quantize(_TWO_PLACES, ROUND_HALF_UP)
    else:
        total = Decimal("0").quantize(_TWO_PLACES)
    return entries, total


def print_summary(report):
    """Print a human-readable summary of a score report."""
    print("=" * 72)
    print("Score Report")
    print(f"Employee ID : {report['employeeId'] or '-'}")
    print(f"Name        : {report['name'] or '-'}")
    print(f"Generated at: {report['generatedAt']}")
    print("-" * 72)
    print(f"{'Module':<24}{'Tests':>8}{'Passed':>8}{'Failed':>8}{'Skipped':>9}{'Pass%':>10}{'Score':>9}")
    for m in report["modules"]:
        pass_pct = Decimal(m["passRate"]) * 100
        print(
            f"{m['module']:<24}{m['totalTests']:>8}{m['passed']:>8}{m['failed']:>8}"
            f"{m['skipped']:>9}{str(pass_pct.quantize(_TWO_PLACES)):>10}{m['score']:>9}"
        )
        if m.get("error"):
            print(f"    error: {m['error']}")
    if not report["modules"]:
        print("No test modules found.")
    print("-" * 72)
    print(f"Total score : {report['totalScore']} / 100")
    print("=" * 72)


def run_scoring(employee_id=None, name=None, reports_dir=REPORTS_DIR, tests_dir=TESTS_DIR, write=True):
    """Run the scoring process and return the report dictionary.

    When ``write`` is True the report is also saved as a JSON file in
    ``reports_dir`` and its path is stored under the ``reportPath`` key.
    """
    entries, total = compute_scores(tests_dir)
    now = datetime.datetime.now(datetime.timezone.utc)
    report = {
        "employeeId": employee_id,
        "name": name,
        "generatedAt": now.isoformat(),
        "modules": entries,
        "totalScore": str(total),
    }
    if write:
        os.makedirs(reports_dir, exist_ok=True)
        path = os.path.join(reports_dir, f"score_report_{now.strftime('%Y%m%d_%H%M%S_%f')}.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2, ensure_ascii=False)
        report["reportPath"] = path
    print_summary(report)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run local scoring for the data processing platform.")
    parser.add_argument("--employee-id", default=None, help="Employee ID of the submitter")
    parser.add_argument("--name", default=None, help="Name of the submitter")
    args = parser.parse_args(argv)
    run_scoring(employee_id=args.employee_id, name=args.name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
