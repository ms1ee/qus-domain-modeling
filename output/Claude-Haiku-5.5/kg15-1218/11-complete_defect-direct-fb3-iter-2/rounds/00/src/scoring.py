"""Local scoring: runs unit tests in tests/ grouped by module and computes pass-rate scores."""

import io
import sys
import unittest
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
ROOT_DIR = SRC_DIR.parent
TESTS_DIR = ROOT_DIR / "tests"


def ensure_paths():
    """Make `src` and the project root importable for test modules."""
    for path in (str(SRC_DIR), str(ROOT_DIR)):
        if path not in sys.path:
            sys.path.insert(0, path)


def discover_test_files(tests_dir=TESTS_DIR):
    """Return sorted list of test_*.py files in the tests directory."""
    tests_dir = Path(tests_dir)
    if not tests_dir.is_dir():
        return []
    return sorted(tests_dir.glob("test_*.py"))


def module_name_of(path):
    """Derive a module name from a test file name, e.g. test_utils.py -> utils."""
    stem = Path(path).stem
    if stem.startswith("test_"):
        return stem[len("test_"):]
    return stem


def _run_file(path, tests_dir):
    loader = unittest.TestLoader()
    suite = loader.discover(
        start_dir=str(tests_dir),
        pattern=Path(path).name,
        top_level_dir=str(tests_dir),
    )
    stream = io.StringIO()
    result = unittest.TextTestRunner(stream=stream, verbosity=0).run(suite)
    total = result.testsRun
    failed_items = list(result.failures) + list(result.errors)
    skipped = len(result.skipped)
    failed = len(failed_items)
    passed = max(total - failed - skipped, 0)
    return {
        "module": module_name_of(path),
        "file": Path(path).name,
        "total": total,
        "passed": passed,
        "failed": failed,
        "skipped": skipped,
        "score": round(passed / total * 100, 2) if total else 0.0,
        "failed_tests": [str(test) for test, _ in failed_items],
    }


def evaluate(tests_dir=TESTS_DIR):
    """Run all module test files and compute per-module and total scores.

    Total score is the mean of module pass rates (0-100).
    """
    ensure_paths()
    modules = [_run_file(path, tests_dir) for path in discover_test_files(tests_dir)]
    total_tests = sum(m["total"] for m in modules)
    passed_tests = sum(m["passed"] for m in modules)
    total_score = round(sum(m["score"] for m in modules) / len(modules), 2) if modules else 0.0
    return {
        "modules": modules,
        "total_tests": total_tests,
        "passed_tests": passed_tests,
        "total_score": total_score,
    }


def format_report(result):
    """Build a human-readable score table."""
    lines = []
    header = f"{'Module':<20}{'Tests':>8}{'Passed':>8}{'Failed':>8}{'Skipped':>9}{'Score':>10}"
    lines.append(header)
    lines.append("-" * len(header))
    for m in result["modules"]:
        lines.append(
            f"{m['module']:<20}{m['total']:>8}{m['passed']:>8}{m['failed']:>8}"
            f"{m['skipped']:>9}{m['score']:>10.2f}"
        )
    lines.append("-" * len(header))
    lines.append(
        f"{'TOTAL':<20}{result['total_tests']:>8}{result['passed_tests']:>8}"
        f"{'':>8}{'':>9}{result['total_score']:>10.2f}"
    )
    failed = [t for m in result["modules"] for t in m["failed_tests"]]
    if failed:
        lines.append("")
        lines.append("Failed tests:")
        lines.extend(f"  - {name}" for name in failed)
    return "\n".join(lines)


if __name__ == "__main__":
    res = evaluate()
    print(format_report(res))
    sys.exit(0)
