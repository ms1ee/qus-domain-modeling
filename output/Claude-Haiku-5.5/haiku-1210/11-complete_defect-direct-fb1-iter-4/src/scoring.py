"""Local scoring utilities.

Runs the unit tests located in the project's tests/ directory, groups the
results by module (test_<module>.py -> <module>), computes pass rates and
scores, and optionally archives the report as JSON.
"""

import datetime
import importlib.util
import io
import json
import os
import re
import unittest


def discover_test_files(tests_dir):
    """Return sorted test file names (test_*.py) found in tests_dir."""
    if not os.path.isdir(tests_dir):
        return []
    return sorted(
        name
        for name in os.listdir(tests_dir)
        if name.startswith("test_") and name.endswith(".py")
    )


def _module_name_from_file(filename):
    """Map 'test_<module>.py' to '<module>'."""
    return filename[len("test_"):-len(".py")]


def _load_test_module(path, name):
    """Import a test module from an explicit file path."""
    spec = importlib.util.spec_from_file_location(f"_scoring_{name}", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load test file: {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run_module_tests(tests_dir, filename):
    """Run all tests of one test file and return a statistics dictionary."""
    name = _module_name_from_file(filename)
    path = os.path.join(tests_dir, filename)
    stats = {
        "total": 0,
        "passed": 0,
        "failed": 0,
        "errors": 0,
        "skipped": 0,
        "pass_rate": 0.0,
        "score": 0.0,
        "load_error": None,
    }

    try:
        module = _load_test_module(path, name)
        suite = unittest.defaultTestLoader.loadTestsFromModule(module)
    except Exception as exc:  # A broken test file counts as a failed module.
        stats["load_error"] = f"{type(exc).__name__}: {exc}"
        stats["total"] = 1
        stats["errors"] = 1
        return stats

    stream = io.StringIO()
    result = unittest.TextTestRunner(stream=stream, verbosity=0).run(suite)

    total = result.testsRun
    failed = len(result.failures)
    errors = len(result.errors)
    skipped = len(result.skipped)
    passed = max(total - failed - errors - skipped, 0)

    stats["total"] = total
    stats["passed"] = passed
    stats["failed"] = failed
    stats["errors"] = errors
    stats["skipped"] = skipped
    if total > 0:
        stats["pass_rate"] = passed / total
    stats["score"] = round(stats["pass_rate"] * 100, 2)
    return stats


def calculate_scores(tests_dir, user_id="anonymous", name="anonymous"):
    """Run every test module and build the scoring report.

    Each module contributes equally to the total score (0-100).
    """
    modules = {}
    for filename in discover_test_files(tests_dir):
        modules[_module_name_from_file(filename)] = run_module_tests(tests_dir, filename)

    if modules:
        total_score = round(sum(m["score"] for m in modules.values()) / len(modules), 2)
    else:
        total_score = 0.0

    return {
        "user_id": user_id,
        "name": name,
        "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
        "modules": modules,
        "total_score": total_score,
    }


def format_report(report):
    """Return a human-readable text representation of a scoring report."""
    lines = []
    lines.append("=" * 72)
    lines.append("Local Score Report")
    lines.append(f"User ID   : {report['user_id']}")
    lines.append(f"Name      : {report['name']}")
    lines.append(f"Timestamp : {report['timestamp']}")
    lines.append("=" * 72)

    if not report["modules"]:
        lines.append("No test files found in the tests/ directory.")
    else:
        header = f"{'Module':<20}{'Total':>8}{'Passed':>8}{'Failed':>8}{'Errors':>8}{'Skipped':>9}{'Rate':>9}{'Score':>9}"
        lines.append(header)
        lines.append("-" * len(header))
        for module_name, m in report["modules"].items():
            lines.append(
                f"{module_name:<20}{m['total']:>8}{m['passed']:>8}{m['failed']:>8}"
                f"{m['errors']:>8}{m['skipped']:>9}"
                f"{m['pass_rate'] * 100:>8.1f}%{m['score']:>9.2f}"
            )
            if m["load_error"]:
                lines.append(f"    load error: {m['load_error']}")
        lines.append("-" * len(header))

    lines.append(f"TOTAL SCORE: {report['total_score']:.2f} / 100")
    lines.append("=" * 72)
    return "\n".join(lines)


def save_report(report, output_dir):
    """Write the report as JSON into output_dir and return the file path."""
    os.makedirs(output_dir, exist_ok=True)
    safe_user = re.sub(r"[^A-Za-z0-9_-]", "_", str(report["user_id"])) or "anonymous"
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    path = os.path.join(output_dir, f"score_{safe_user}_{stamp}.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2, ensure_ascii=False)
    return path
