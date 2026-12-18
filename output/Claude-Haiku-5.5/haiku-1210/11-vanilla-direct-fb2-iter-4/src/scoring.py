"""Local scoring: run unit tests and compute per-module pass rates and total score."""

import datetime
import io
import json
import os
import re
import unittest
from collections import OrderedDict


def _iter_tests(suite):
    """Yield all leaf tests of a (possibly nested) suite."""
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _iter_tests(item)
        else:
            yield item


def _base_test(test):
    """Map a subtest wrapper back to its owning test case."""
    return getattr(test, "test_case", test)


def _module_of(test_id):
    return test_id.split(".")[0]


def run_tests(tests_dir):
    """Discover and run all tests under tests_dir and collect per-module statistics."""
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=tests_dir, top_level_dir=tests_dir)
    # Collect leaf tests before running: TestSuite.run releases references.
    leaves = [_base_test(t) for t in _iter_tests(suite)]

    stream = io.StringIO()
    runner = unittest.TextTestRunner(stream=stream, verbosity=0)
    result = runner.run(suite)

    failed = {_base_test(t).id() for t, _ in list(result.failures) + list(result.errors)}
    skipped = {_base_test(t).id() for t, _ in result.skipped}

    modules = OrderedDict()
    for test in leaves:
        test_id = test.id()
        stats = modules.setdefault(
            _module_of(test_id),
            {"total": 0, "passed": 0, "failed": 0, "skipped": 0},
        )
        stats["total"] += 1
        if test_id in failed:
            stats["failed"] += 1
        elif test_id in skipped:
            stats["skipped"] += 1
        else:
            stats["passed"] += 1

    return {
        "modules": modules,
        "output": stream.getvalue(),
        "tests_run": result.testsRun,
        "successful": result.wasSuccessful(),
    }


def compute_scores(modules):
    """Compute per-module scores (pass rate * 100) and the total score (mean of modules)."""
    module_scores = OrderedDict()
    for name, stats in modules.items():
        total = stats["total"]
        score = round(stats["passed"] / total * 100, 2) if total else 0.0
        module_scores[name] = score
    total_score = (
        round(sum(module_scores.values()) / len(module_scores), 2)
        if module_scores
        else 0.0
    )
    total_tests = sum(s["total"] for s in modules.values())
    total_passed = sum(s["passed"] for s in modules.values())
    overall_rate = round(total_passed / total_tests * 100, 2) if total_tests else 0.0
    return {
        "module_scores": module_scores,
        "total_score": total_score,
        "overall_pass_rate": overall_rate,
        "total_tests": total_tests,
        "total_passed": total_passed,
    }


def _safe_name(text):
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", text).strip("_") or "anonymous"


def format_report(summary):
    """Return a human-readable text report."""
    lines = []
    lines.append("=" * 60)
    lines.append("Local Score Report")
    lines.append("=" * 60)
    lines.append(f"Time      : {summary['timestamp']}")
    lines.append(f"User ID   : {summary['user_id'] or '-'}")
    lines.append(f"Name      : {summary['name'] or '-'}")
    lines.append("-" * 60)
    lines.append(f"{'Module':<30}{'Total':>7}{'Pass':>7}{'Fail':>7}{'Skip':>7}{'Score':>9}")
    for name, stats in summary["modules"].items():
        score = summary["scores"]["module_scores"][name]
        lines.append(
            f"{name:<30}{stats['total']:>7}{stats['passed']:>7}"
            f"{stats['failed']:>7}{stats['skipped']:>7}{score:>8.2f}%"
        )
    lines.append("-" * 60)
    lines.append(f"Overall pass rate : {summary['scores']['overall_pass_rate']:.2f}%")
    lines.append(f"TOTAL SCORE       : {summary['scores']['total_score']:.2f} / 100")
    lines.append("=" * 60)
    return "\n".join(lines)


def write_report(report_dir, summary):
    """Write JSON and text reports into report_dir; return the two file paths."""
    os.makedirs(report_dir, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    base = f"score_{_safe_name(summary['user_id'] or 'anonymous')}_{stamp}"
    json_path = os.path.join(report_dir, base + ".json")
    txt_path = os.path.join(report_dir, base + ".txt")
    serializable = {
        "timestamp": summary["timestamp"],
        "user_id": summary["user_id"],
        "name": summary["name"],
        "modules": summary["modules"],
        "scores": summary["scores"],
    }
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(serializable, f, indent=2, ensure_ascii=False)
    with open(txt_path, "w", encoding="utf-8") as f:
        f.write(format_report(summary) + "\n")
    return json_path, txt_path


def run_evaluation(tests_dir, report_dir, user_id=None, name=None, verbose=False):
    """Run tests, compute scores, print and archive the report. Returns the summary dict."""
    run = run_tests(tests_dir)
    if verbose:
        print(run["output"])
    summary = {
        "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
        "user_id": user_id,
        "name": name,
        "modules": run["modules"],
        "scores": compute_scores(run["modules"]),
        "successful": run["successful"],
    }
    print(format_report(summary))
    json_path, txt_path = write_report(report_dir, summary)
    print(f"Report written to: {json_path}")
    print(f"Report written to: {txt_path}")
    return summary
