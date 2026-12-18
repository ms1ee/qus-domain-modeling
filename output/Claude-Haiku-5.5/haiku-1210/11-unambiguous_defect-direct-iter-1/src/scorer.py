"""Local test runner and score calculator.

Discovers every test_*.py file in the project's tests/ directory, runs each
module independently, computes per-module pass rates and an overall total score.
"""

import io
import os
import sys
import unittest

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")

if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)


def _discover_test_files():
    """Return sorted names of test_*.py files in TESTS_DIR."""
    if not os.path.isdir(TESTS_DIR):
        return []
    return sorted(
        name for name in os.listdir(TESTS_DIR)
        if name.startswith("test_") and name.endswith(".py")
    )


def run_tests(verbosity=2):
    """Run all tests and return True if every test passed."""
    loader = unittest.TestLoader()
    if not os.path.isdir(TESTS_DIR):
        print("No tests directory found at {}".format(TESTS_DIR))
        return False
    suite = loader.discover(start_dir=TESTS_DIR, top_level_dir=TESTS_DIR)
    runner = unittest.TextTestRunner(verbosity=verbosity)
    result = runner.run(suite)
    return result.wasSuccessful()


def score_tests():
    """Run each test module separately and compute scores.

    Returns a report dict:
        {
          "modules": {
            "<module_name>": {
              "total": int, "passed": int, "failed": int,
              "skipped": int, "score": float  # 0-100
            }, ...
          },
          "total_score": float  # mean of module scores, 0-100
        }
    """
    report = {"modules": {}, "total_score": 0.0}

    for filename in _discover_test_files():
        module_name = filename[:-3]
        loader = unittest.TestLoader()
        suite = loader.discover(
            start_dir=TESTS_DIR,
            pattern=filename,
            top_level_dir=TESTS_DIR,
        )
        stream = io.StringIO()
        runner = unittest.TextTestRunner(stream=stream, verbosity=0)
        result = runner.run(suite)

        total = result.testsRun
        failed = len(result.failures) + len(result.errors)
        skipped = len(result.skipped)
        passed = max(total - failed - skipped, 0)
        rate = (passed / total) if total else 0.0

        report["modules"][module_name] = {
            "total": total,
            "passed": passed,
            "failed": failed,
            "skipped": skipped,
            "score": round(rate * 100.0, 2),
        }

    scores = [info["score"] for info in report["modules"].values()]
    if scores:
        report["total_score"] = round(sum(scores) / len(scores), 2)
    return report


def print_report(report):
    """Print a human-readable score table."""
    print("=" * 66)
    print("{:<28}{:>8}{:>8}{:>8}{:>8}{:>10}".format(
        "Module", "Total", "Passed", "Failed", "Skipped", "Score"))
    print("-" * 66)
    for name, info in report["modules"].items():
        print("{:<28}{:>8}{:>8}{:>8}{:>8}{:>10.2f}".format(
            name, info["total"], info["passed"], info["failed"],
            info["skipped"], info["score"]))
    print("-" * 66)
    print("Total score: {:.2f} / 100".format(report["total_score"]))
    print("=" * 66)


def all_passed(report):
    """Return True if every module has no failures or errors."""
    return all(info["failed"] == 0 and info["total"] > 0
               for info in report["modules"].values()) and bool(report["modules"])


if __name__ == "__main__":
    scoring_report = score_tests()
    print_report(scoring_report)
    sys.exit(0 if all_passed(scoring_report) else 1)
