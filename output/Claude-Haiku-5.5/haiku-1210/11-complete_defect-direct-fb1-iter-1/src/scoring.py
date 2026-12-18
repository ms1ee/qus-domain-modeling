"""Local scoring: runs the unit tests in tests/ and reports pass rates per feature."""

import io
import json
import re
import sys
import unittest
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = PROJECT_ROOT / "src"
TESTS_DIR = PROJECT_ROOT / "tests"
REPORT_DIR = PROJECT_ROOT / "reports"


def _ensure_src_on_path():
    src = str(SRC_DIR)
    if src not in sys.path:
        sys.path.insert(0, src)


def _iter_tests(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _iter_tests(item)
        else:
            yield item


def run_tests():
    """Discover and run all tests in tests/.

    Returns a dict with per-feature statistics and overall counts.
    Each feature corresponds to a test class.
    """
    _ensure_src_on_path()
    features = {}
    if not TESTS_DIR.is_dir():
        return {"features": features, "total": 0, "passed": 0, "errors_output": "tests/ directory not found"}

    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=str(TESTS_DIR), pattern="test_*.py", top_level_dir=str(TESTS_DIR))
    result = unittest.TestResult()
    stream = io.StringIO()
    result_stream_text = ""
    suite.run(result)

    failed_ids = {test.id() for test, _ in result.failures}
    failed_ids |= {test.id() for test, _ in result.errors}
    skipped_ids = {test.id() for test, _ in result.skipped}

    for test in _iter_tests(suite):
        cls = test.__class__
        key = f"{cls.__module__}.{cls.__name__}"
        entry = features.setdefault(key, {"module": cls.__module__, "class": cls.__name__, "total": 0, "passed": 0})
        entry["total"] += 1
        if test.id() not in failed_ids and test.id() not in skipped_ids:
            entry["passed"] += 1

    for entry in features.values():
        entry["score"] = round(entry["passed"] / entry["total"] * 100, 2) if entry["total"] else 0.0

    total = sum(e["total"] for e in features.values())
    passed = sum(e["passed"] for e in features.values())
    return {
        "features": features,
        "total": total,
        "passed": passed,
        "errors_output": stream.getvalue() + result_stream_text,
        "run_ok": result.wasSuccessful(),
    }


def _safe_name(value):
    return re.sub(r"[^A-Za-z0-9_-]", "_", str(value)) or "anonymous"


def run_scoring(user_id="anonymous", name="anonymous", report_dir=None):
    """Run tests, print a score table and write a JSON report.

    Returns 0 if all tests passed, otherwise 1.
    """
    stats = run_tests()
    features = stats["features"]
    total = stats["total"]
    passed = stats["passed"]
    total_score = round(passed / total * 100, 2) if total else 0.0

    print("=" * 60)
    print("Local Score Report")
    print(f"User ID : {user_id}")
    print(f"Name    : {name}")
    print("-" * 60)
    print(f"{'Feature':<40}{'Passed':>8}{'Total':>8}{'Score':>10}")
    for key in sorted(features):
        e = features[key]
        print(f"{e['class']:<40}{e['passed']:>8}{e['total']:>8}{e['score']:>9.2f}%")
    print("-" * 60)
    print(f"{'TOTAL':<40}{passed:>8}{total:>8}{total_score:>9.2f}%")
    print("=" * 60)

    target_dir = Path(report_dir) if report_dir else REPORT_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = target_dir / f"score_{_safe_name(user_id)}_{timestamp}.json"
    report = {
        "user_id": str(user_id),
        "name": str(name),
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "total_tests": total,
        "passed_tests": passed,
        "total_score": total_score,
        "features": [features[k] for k in sorted(features)],
    }
    with open(report_path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2, ensure_ascii=False)
    print(f"Report saved to: {report_path}")

    return 0 if stats.get("run_ok") and total > 0 and passed == total else 1
