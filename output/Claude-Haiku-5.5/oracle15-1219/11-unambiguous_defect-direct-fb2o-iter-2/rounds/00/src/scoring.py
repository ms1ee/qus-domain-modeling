"""Local scoring script.

Runs every unit test module under tests/ (each test_*.py file is treated as one
functional module), computes per-module pass rates, and produces detailed and
total scores. Results can be archived to a JSON file together with the user's
identity.
"""

import datetime
import glob
import importlib.util
import io
import json
import os
import sys
import unittest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(PROJECT_ROOT, "src")
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")


def _ensure_import_paths():
    for path in (PROJECT_ROOT, SRC_DIR, TESTS_DIR):
        if path not in sys.path:
            sys.path.insert(0, path)


def discover_test_files(tests_dir=TESTS_DIR):
    """Return a sorted list of test module file paths in tests_dir."""
    return sorted(glob.glob(os.path.join(tests_dir, "test_*.py")))


def run_module_tests(test_file):
    """Run the tests in a single test file and return a result summary dict."""
    module_name = os.path.splitext(os.path.basename(test_file))[0]
    summary = {
        "module": module_name,
        "file": os.path.relpath(test_file, PROJECT_ROOT),
        "total": 0,
        "passed": 0,
        "failed": 0,
        "score": 0.0,
        "load_error": None,
    }

    try:
        spec = importlib.util.spec_from_file_location(f"_scored_{module_name}", test_file)
        if spec is None or spec.loader is None:
            raise ImportError(f"cannot load test file {test_file}")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    except Exception as exc:  # report load errors as a failed module
        summary["load_error"] = f"{type(exc).__name__}: {exc}"
        return summary

    loader = unittest.TestLoader()
    suite = loader.loadTestsFromModule(module)
    stream = io.StringIO()
    result = unittest.TextTestRunner(stream=stream, verbosity=0).run(suite)

    total = result.testsRun
    failed = len(result.failures) + len(result.errors)
    passed = max(total - failed, 0)
    summary.update(
        {
            "total": total,
            "passed": passed,
            "failed": failed,
            "score": round(passed / total * 100.0, 2) if total else 0.0,
        }
    )
    return summary


def run_scoring(identity=None, output_path=None, tests_dir=TESTS_DIR):
    """Score all test modules and return a report dict.

    Args:
        identity: optional dict with keys such as 'employee_id' and 'name'.
        output_path: optional path to write the JSON report to.
        tests_dir: directory containing test_*.py files.

    Returns:
        dict with 'identity', 'timestamp', 'modules', 'total_score',
        'total_passed', 'total_tests'.
    """
    _ensure_import_paths()
    modules = [run_module_tests(path) for path in discover_test_files(tests_dir)]

    if modules:
        total_score = round(sum(m["score"] for m in modules) / len(modules), 2)
    else:
        total_score = 0.0

    report = {
        "identity": identity or {},
        "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
        "modules": modules,
        "total_score": total_score,
        "total_passed": sum(m["passed"] for m in modules),
        "total_tests": sum(m["total"] for m in modules),
    }

    if output_path:
        directory = os.path.dirname(os.path.abspath(output_path))
        os.makedirs(directory, exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2, ensure_ascii=False)

    return report


def format_report(report):
    """Return a human-readable text representation of a scoring report."""
    lines = []
    identity = report.get("identity") or {}
    if identity:
        lines.append("Identity: " + ", ".join(f"{k}={v}" for k, v in identity.items()))
    lines.append(f"Timestamp: {report.get('timestamp', '')}")
    lines.append("-" * 72)
    lines.append(f"{'Module':<32}{'Passed':>8}{'Total':>8}{'Score':>10}")
    lines.append("-" * 72)
    for m in report.get("modules", []):
        lines.append(f"{m['module']:<32}{m['passed']:>8}{m['total']:>8}{m['score']:>9.2f}%")
        if m.get("load_error"):
            lines.append(f"    load error: {m['load_error']}")
    if not report.get("modules"):
        lines.append("No test modules found.")
    lines.append("-" * 72)
    lines.append(
        f"Total: {report.get('total_passed', 0)}/{report.get('total_tests', 0)} tests passed"
    )
    lines.append(f"Total score: {report.get('total_score', 0.0):.2f} / 100")
    return "\n".join(lines)


if __name__ == "__main__":
    print(format_report(run_scoring()))
