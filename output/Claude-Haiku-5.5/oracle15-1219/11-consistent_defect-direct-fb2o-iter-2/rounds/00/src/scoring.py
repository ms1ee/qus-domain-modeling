"""Local score feedback: runs unit tests per module and reports pass rates."""

import datetime
import io
import json
import unittest
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
ROOT_DIR = SRC_DIR.parent
TESTS_DIR = ROOT_DIR / "tests"

# (display name, test module file stem under tests/)
MODULES = [
    ("Numeric Comparator", "test_comparator"),
    ("Conditional Filter", "test_filter"),
    ("Dynamic Adder Generator", "test_adder"),
    ("Unique List Extractor", "test_unique"),
    ("Recursive Replacer", "test_replacer"),
    ("Batch Mapper & Replacer", "test_mapper"),
]


def _evaluate_module(display_name, stem):
    test_file = TESTS_DIR / f"{stem}.py"
    result_row = {
        "module": display_name,
        "test_file": test_file.name,
        "total": 0,
        "passed": 0,
        "failed": 0,
        "score": 0.0,
        "status": "ok",
    }
    if not test_file.exists():
        result_row["status"] = "missing"
        return result_row

    loader = unittest.TestLoader()
    suite = loader.discover(
        start_dir=str(TESTS_DIR),
        pattern=test_file.name,
        top_level_dir=str(TESTS_DIR),
    )
    runner = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0)
    outcome = runner.run(suite)

    total = outcome.testsRun
    failed = len(outcome.failures) + len(outcome.errors)
    passed = max(total - failed, 0)
    result_row.update(
        {
            "total": total,
            "passed": passed,
            "failed": failed,
            "score": round(passed / total * 100, 2) if total else 0.0,
            "status": "ok" if total and failed == 0 else "failed",
        }
    )
    return result_row


def run_scoring(user_id=None, name=None, output=None):
    """Evaluate all modules, print a score report, and optionally save JSON.

    Returns:
        0 if every module passes all of its tests, otherwise 1.
    """
    rows = [_evaluate_module(display, stem) for display, stem in MODULES]
    total_score = round(sum(r["score"] for r in rows) / len(rows), 2) if rows else 0.0
    timestamp = datetime.datetime.now().isoformat(timespec="seconds")

    print("=" * 72)
    print("Score Report")
    print(f"Name:      {name or '-'}")
    print(f"User ID:   {user_id or '-'}")
    print(f"Timestamp: {timestamp}")
    print("=" * 72)
    header = f"{'Module':<28}{'Tests':>7}{'Passed':>8}{'Failed':>8}{'Score':>9}  Status"
    print(header)
    print("-" * len(header))
    for r in rows:
        print(
            f"{r['module']:<28}{r['total']:>7}{r['passed']:>8}{r['failed']:>8}"
            f"{r['score']:>8.2f}%  {r['status']}"
        )
    print("-" * len(header))
    print(f"Total score: {total_score:.2f} / 100")

    if output:
        report = {
            "name": name,
            "user_id": user_id,
            "timestamp": timestamp,
            "modules": rows,
            "total_score": total_score,
        }
        out_path = Path(output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"Report saved to: {out_path}")

    all_passed = all(r["status"] == "ok" for r in rows)
    return 0 if all_passed else 1
