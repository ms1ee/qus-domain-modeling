"""Local scoring: runs the unit tests and computes per-module pass rates and total score."""

import collections
import io
import os
import unittest


def _iter_tests(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _iter_tests(item)
        else:
            yield item


def load_suite(tests_dir):
    """Discover all tests in tests_dir."""
    loader = unittest.TestLoader()
    return loader.discover(start_dir=tests_dir, pattern="test*.py",
                           top_level_dir=os.path.dirname(os.path.abspath(tests_dir)))


def run_tests(tests_dir, verbosity=1, stream=None):
    """Run all tests and return (result, suite)."""
    suite = load_suite(tests_dir)
    stream = stream or io.StringIO()
    runner = unittest.TextTestRunner(stream=stream, verbosity=verbosity)
    result = runner.run(suite)
    return result, suite


def compute_scores(result, suite):
    """Compute pass statistics per module and overall.

    Returns a dict:
      {
        "modules": {module_name: {"total": int, "passed": int, "score": float}},
        "total": int, "passed": int, "total_score": float
      }
    Scores are percentages rounded to two decimals.
    """
    failed_ids = set()
    for test, _ in list(result.failures) + list(result.errors):
        failed_ids.add(test.id())
    skipped_ids = {test.id() for test, _ in result.skipped}

    counts = collections.OrderedDict()
    for test in _iter_tests(suite):
        module = type(test).__module__
        entry = counts.setdefault(module, {"total": 0, "passed": 0})
        entry["total"] += 1
        tid = test.id()
        if tid not in failed_ids and tid not in skipped_ids:
            entry["passed"] += 1

    modules = {}
    total = passed = 0
    for module, entry in counts.items():
        score = round(entry["passed"] / entry["total"] * 100, 2) if entry["total"] else 0.0
        modules[module] = {"total": entry["total"], "passed": entry["passed"], "score": score}
        total += entry["total"]
        passed += entry["passed"]
    total_score = round(passed / total * 100, 2) if total else 0.0
    return {"modules": modules, "total": total, "passed": passed, "total_score": total_score}


def format_report(scores, user_id=None, user_name=None):
    """Return a human-readable text report."""
    lines = ["=" * 60, "Local Score Report", "=" * 60]
    if user_id:
        lines.append(f"Employee ID : {user_id}")
    if user_name:
        lines.append(f"Name        : {user_name}")
    lines.append("")
    lines.append(f"{'Module':<40}{'Passed':>8}{'Total':>8}{'Score':>10}")
    lines.append("-" * 66)
    for module, info in scores["modules"].items():
        lines.append(f"{module:<40}{info['passed']:>8}{info['total']:>8}{info['score']:>9.2f}%")
    lines.append("-" * 66)
    lines.append(f"{'TOTAL':<40}{scores['passed']:>8}{scores['total']:>8}{scores['total_score']:>9.2f}%")
    lines.append("=" * 60)
    return "\n".join(lines)
