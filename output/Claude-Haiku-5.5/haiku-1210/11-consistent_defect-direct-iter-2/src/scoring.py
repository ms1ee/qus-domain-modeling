"""Local scoring: computes per-module pass rates and a total score."""

import datetime
import io
import json
import os
import re
import unittest


def _run_suite(module, suite):
    stream = io.StringIO()
    result = unittest.TextTestRunner(stream=stream, verbosity=1).run(suite)
    total = result.testsRun
    failed = len(result.failures) + len(result.errors)
    skipped = len(result.skipped)
    passed = max(total - failed - skipped, 0)
    pass_rate = (passed / total * 100.0) if total else 0.0
    return {
        "module": module,
        "total": total,
        "passed": passed,
        "failed": failed,
        "skipped": skipped,
        "pass_rate": round(pass_rate, 2),
        "output": stream.getvalue(),
    }


def compute_module_results(tests_dir):
    """Run each tests/test_<module>.py file and return a list of result dicts."""
    results = []
    if not os.path.isdir(tests_dir):
        return results
    loader = unittest.TestLoader()
    for fname in sorted(os.listdir(tests_dir)):
        if not (fname.startswith("test_") and fname.endswith(".py")):
            continue
        module = fname[len("test_"):-len(".py")]
        suite = loader.discover(start_dir=tests_dir, pattern=fname)
        results.append(_run_suite(module, suite))
    return results


def build_report(tests_dir, employee_id="unknown", name="unknown"):
    """Build a scoring report. Total score is the mean of module pass rates (0-100)."""
    modules = compute_module_results(tests_dir)
    if modules:
        total_score = round(sum(m["pass_rate"] for m in modules) / len(modules), 2)
    else:
        total_score = 0.0
    return {
        "employee_id": str(employee_id),
        "name": str(name),
        "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
        "modules": modules,
        "total_score": total_score,
        "max_score": 100.0,
    }


def format_report(report):
    """Return a human-readable text version of a report."""
    lines = [
        "=" * 60,
        "Local Score Report",
        f"Employee ID : {report['employee_id']}",
        f"Name        : {report['name']}",
        f"Timestamp   : {report['timestamp']}",
        "-" * 60,
        f"{'Module':<20}{'Total':>8}{'Passed':>8}{'Failed':>8}{'Skipped':>9}{'Score':>10}",
    ]
    for m in report["modules"]:
        lines.append(
            f"{m['module']:<20}{m['total']:>8}{m['passed']:>8}"
            f"{m['failed']:>8}{m['skipped']:>9}{m['pass_rate']:>9.2f}%"
        )
    if not report["modules"]:
        lines.append("No test modules found.")
    lines.append("-" * 60)
    lines.append(f"Total score: {report['total_score']:.2f} / {report['max_score']:.2f}")
    lines.append("=" * 60)
    return "\n".join(lines)


def _safe(text):
    return re.sub(r"[^A-Za-z0-9_-]", "_", str(text)) or "unknown"


def save_report(report, directory):
    """Save the report as JSON in directory and return the file path."""
    os.makedirs(directory, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"score_{_safe(report['employee_id'])}_{stamp}.json"
    path = os.path.join(directory, filename)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
    return path
