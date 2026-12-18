"""Local scoring: runs unit tests per module and reports pass rates."""

import io
import os
import unittest


def _project_root():
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _module_name(test_file):
    base = os.path.splitext(test_file)[0]
    if base.startswith("test_"):
        base = base[len("test_"):]
    return base


def compute_scores(tests_dir=None, src_dir=None):
    """Run every ``test_*.py`` file in ``tests_dir`` and compute pass rates.

    Returns a dict:
        {
          "modules": [
             {"module": str, "total": int, "passed": int, "failed": int,
              "errors": int, "skipped": int, "pass_rate": float}, ...
          ],
          "total": int, "passed": int, "score": float   # score in 0..100
        }
    """
    root = _project_root()
    tests_dir = tests_dir or os.path.join(root, "tests")
    src_dir = src_dir or os.path.join(root, "src")

    import sys
    for path in (src_dir, tests_dir):
        if path not in sys.path:
            sys.path.insert(0, path)

    modules = []
    if os.path.isdir(tests_dir):
        test_files = sorted(
            f for f in os.listdir(tests_dir)
            if f.startswith("test_") and f.endswith(".py")
        )
    else:
        test_files = []

    loader = unittest.TestLoader()
    for test_file in test_files:
        suite = loader.discover(start_dir=tests_dir, pattern=test_file, top_level_dir=tests_dir)
        runner = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0)
        result = runner.run(suite)
        total = result.testsRun
        failed = len(result.failures)
        errors = len(result.errors)
        skipped = len(result.skipped)
        passed = max(total - failed - errors - skipped, 0)
        pass_rate = (passed / total) if total else 0.0
        modules.append({
            "module": _module_name(test_file),
            "total": total,
            "passed": passed,
            "failed": failed,
            "errors": errors,
            "skipped": skipped,
            "pass_rate": round(pass_rate, 4),
        })

    grand_total = sum(m["total"] for m in modules)
    grand_passed = sum(m["passed"] for m in modules)
    score = round(grand_passed / grand_total * 100, 2) if grand_total else 0.0
    return {
        "modules": modules,
        "total": grand_total,
        "passed": grand_passed,
        "score": score,
    }


def format_report(scores):
    lines = [
        f"{'Module':<20}{'Total':>8}{'Passed':>8}{'Failed':>8}{'Errors':>8}{'Skipped':>9}{'Pass%':>9}",
        "-" * 70,
    ]
    for m in scores["modules"]:
        lines.append(
            f"{m['module']:<20}{m['total']:>8}{m['passed']:>8}{m['failed']:>8}"
            f"{m['errors']:>8}{m['skipped']:>9}{m['pass_rate'] * 100:>8.2f}%"
        )
    lines.append("-" * 70)
    lines.append(f"Total tests: {scores['total']}, passed: {scores['passed']}")
    lines.append(f"TOTAL SCORE: {scores['score']:.2f} / 100")
    return "\n".join(lines)


if __name__ == "__main__":
    print(format_report(compute_scores()))
