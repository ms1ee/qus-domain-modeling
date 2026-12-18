"""Local scoring: runs unit tests per module and computes pass-rate scores."""

import io
import os
import unittest

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")


def discover_test_files(tests_dir=TESTS_DIR):
    """Return sorted list of test file names matching ``test_*.py``."""
    if not os.path.isdir(tests_dir):
        return []
    return sorted(
        f for f in os.listdir(tests_dir)
        if f.startswith("test_") and f.endswith(".py")
    )


def module_name_from_file(filename):
    """Map ``test_<module>.py`` to ``<module>``."""
    return filename[len("test_"):-len(".py")]


def run_test_file(tests_dir, filename):
    """Run a single test file and return a dict with run statistics."""
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=tests_dir, pattern=filename,
                            top_level_dir=tests_dir)
    runner = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0)
    result = runner.run(suite)
    total = result.testsRun
    failed = len(result.failures) + len(result.errors)
    passed = total - failed
    return {
        "total": total,
        "passed": passed,
        "failed": failed,
        "failures": [str(t) for t, _ in result.failures + result.errors],
    }


def compute_scores(tests_dir=TESTS_DIR):
    """Run all module test files and compute scores.

    Each module's score is its pass rate (0-100). The total score is the
    average of module scores, rounded to two decimals.
    """
    modules = []
    for filename in discover_test_files(tests_dir):
        stats = run_test_file(tests_dir, filename)
        total = stats["total"]
        rate = round(stats["passed"] / total * 100, 2) if total else 0.0
        modules.append({
            "module": module_name_from_file(filename),
            "file": filename,
            "total": total,
            "passed": stats["passed"],
            "failed": stats["failed"],
            "score": rate,
            "failures": stats["failures"],
        })
    if modules:
        total_score = round(sum(m["score"] for m in modules) / len(modules), 2)
    else:
        total_score = 0.0
    all_passed = all(m["failed"] == 0 and m["total"] > 0 for m in modules) if modules else False
    return {"modules": modules, "total_score": total_score, "all_passed": all_passed}


def format_report(report):
    """Build a human-readable text report from ``compute_scores`` output."""
    lines = ["=" * 60, "Module Score Report", "=" * 60]
    lines.append(f"{'Module':<20}{'Passed':>8}{'Total':>8}{'Score':>10}")
    lines.append("-" * 60)
    for m in report["modules"]:
        lines.append(f"{m['module']:<20}{m['passed']:>8}{m['total']:>8}{m['score']:>9.2f}%")
    lines.append("-" * 60)
    lines.append(f"Total score: {report['total_score']:.2f} / 100")
    if report["modules"]:
        failures = [f for m in report["modules"] for f in m["failures"]]
        if failures:
            lines.append("")
            lines.append("Failed tests:")
            lines.extend(f"  - {f}" for f in failures)
    return "\n".join(lines)


def main():
    report = compute_scores()
    print(format_report(report))
    return 0 if report["all_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
