"""Local scoring script: computes per-module pass rates and a total score."""

import argparse
import io
import json
import os
import re
import sys
import unittest
from datetime import datetime

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
_ROOT_DIR = os.path.dirname(_SRC_DIR)
for _p in (_ROOT_DIR, _SRC_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

TESTS_DIR = os.path.join(_ROOT_DIR, "tests")
REPORTS_DIR = os.path.join(_ROOT_DIR, "reports")
TOTAL_POINTS = 100.0

# module name -> test file name in tests/
MODULES = {
    "comparator": "test_comparator.py",
    "filtering": "test_filtering.py",
    "adder": "test_adder.py",
    "unique": "test_unique.py",
    "replacer": "test_replacer.py",
    "mapper": "test_mapper.py",
}


def score_module(test_file):
    """Run one module's tests and return counts and pass rate."""
    path = os.path.join(TESTS_DIR, test_file)
    if not os.path.isfile(path):
        return {"total": 0, "passed": 0, "pass_rate": 0.0, "note": "test file missing"}

    loader = unittest.TestLoader()
    suite = loader.discover(TESTS_DIR, pattern=test_file, top_level_dir=TESTS_DIR)
    runner = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0)
    result = runner.run(suite)

    total = result.testsRun
    failed = len(result.failures) + len(result.errors)
    passed = max(total - failed, 0)
    pass_rate = (passed / total) if total else 0.0
    note = "" if total else "no tests collected"
    return {"total": total, "passed": passed, "pass_rate": round(pass_rate, 4), "note": note}


def build_report(name=None, employee_id=None):
    """Compute the score report for all modules."""
    per_module = {}
    per_module_points = TOTAL_POINTS / len(MODULES)
    total_score = 0.0
    for module, test_file in MODULES.items():
        info = score_module(test_file)
        score = round(per_module_points * info["pass_rate"], 2)
        info["max_score"] = round(per_module_points, 2)
        info["score"] = score
        per_module[module] = info
        total_score += score

    return {
        "name": name or "",
        "employee_id": employee_id or "",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "modules": per_module,
        "total_score": round(total_score, 2),
        "max_total_score": TOTAL_POINTS,
    }


def _safe_filename(text):
    return re.sub(r"[^A-Za-z0-9_-]+", "_", text).strip("_") or "anonymous"


def print_report(report):
    print("=" * 64)
    print("Score Report")
    print("=" * 64)
    print(f"Name        : {report['name'] or '-'}")
    print(f"Employee ID : {report['employee_id'] or '-'}")
    print(f"Generated   : {report['generated_at']}")
    print("-" * 64)
    print(f"{'Module':<14}{'Passed':>10}{'Total':>8}{'Pass Rate':>12}{'Score':>10}")
    for module, info in report["modules"].items():
        rate = f"{info['pass_rate'] * 100:.1f}%"
        line = f"{module:<14}{info['passed']:>10}{info['total']:>8}{rate:>12}{info['score']:>10.2f}"
        print(line)
        if info["note"]:
            print(f"{'':<14}note: {info['note']}")
    print("-" * 64)
    print(f"Total Score : {report['total_score']:.2f} / {report['max_total_score']:.2f}")
    print("=" * 64)


def run_scoring(name=None, employee_id=None, output_dir=None):
    """Compute, print, and archive the score report. Returns the report dict."""
    report = build_report(name, employee_id)
    print_report(report)

    out_dir = output_dir or REPORTS_DIR
    os.makedirs(out_dir, exist_ok=True)
    identity = employee_id or name or "anonymous"
    filename = f"{_safe_filename(identity)}_score.json"
    path = os.path.join(out_dir, filename)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2, ensure_ascii=False)
    print(f"Report saved to: {path}")
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description="Local scoring script.")
    parser.add_argument("--name", default=None, help="Participant name")
    parser.add_argument("--id", dest="employee_id", default=None, help="Employee ID")
    args = parser.parse_args(argv)
    run_scoring(args.name, args.employee_id)
    return 0


if __name__ == "__main__":
    sys.exit(main())
