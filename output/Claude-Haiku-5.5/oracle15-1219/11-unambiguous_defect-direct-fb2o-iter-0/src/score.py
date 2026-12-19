"""Local scoring script.

Discovers the unit tests in the ``tests/`` directory, computes the pass rate of
every functional module, produces a detailed score report and optionally
archives it as JSON together with the user's identity.

Usage:
    python src/score.py [--user-id ID] [--name NAME] [--output-dir DIR]
"""

import argparse
import datetime
import io
import json
import os
import re
import sys
import unittest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(PROJECT_ROOT, "src")
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")
DEFAULT_OUTPUT_DIR = os.path.join(PROJECT_ROOT, "reports")


def _ensure_import_paths():
    """Make sure the src/ package directory is importable by tests."""
    if SRC_DIR not in sys.path:
        sys.path.insert(0, SRC_DIR)


def build_suite(tests_dir=TESTS_DIR):
    """Discover all ``test_*.py`` files in ``tests_dir``."""
    _ensure_import_paths()
    if not os.path.isdir(tests_dir):
        return unittest.TestSuite()
    loader = unittest.TestLoader()
    return loader.discover(
        start_dir=tests_dir,
        pattern="test_*.py",
        top_level_dir=tests_dir,
    )


def run_tests(suite, verbosity=1, stream=None):
    """Run a test suite and return the unittest result object."""
    runner = unittest.TextTestRunner(
        stream=stream if stream is not None else sys.stdout,
        verbosity=verbosity,
    )
    return runner.run(suite)


def iter_tests(suite):
    """Yield every leaf test case of a (possibly nested) suite."""
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from iter_tests(item)
        else:
            yield item


def _module_key(test):
    """Map a test case to its functional module name (e.g. ``utils``)."""
    if type(test).__name__ == "_FailedTest":
        # Import failure: the method name holds the module name.
        name = str(getattr(test, "_testMethodName", "unknown"))
        name = name.rsplit(".", 1)[-1]
    else:
        name = type(test).__module__.rsplit(".", 1)[-1]
    if name.startswith("test_"):
        name = name[len("test_"):]
    return name or "unknown"


def compute_scores(suite, result):
    """Compute per-module pass rates and the total score (0-100).

    Each module contributes equally to the total score.
    """
    failed_ids = {t.id() for t, _ in result.failures}
    failed_ids.update(t.id() for t, _ in result.errors)
    skipped_ids = {t.id() for t, _ in result.skipped}

    modules = {}
    for test in iter_tests(suite):
        key = _module_key(test)
        entry = modules.setdefault(key, {"total": 0, "passed": 0})
        entry["total"] += 1
        if test.id() not in failed_ids and test.id() not in skipped_ids:
            entry["passed"] += 1

    for entry in modules.values():
        total = entry["total"]
        rate = entry["passed"] / total if total else 0.0
        entry["pass_rate"] = round(rate * 100.0, 2)
        entry["score"] = round(rate * 100.0, 2)

    if modules:
        total_score = sum(m["score"] for m in modules.values()) / len(modules)
    else:
        total_score = 0.0

    return {
        "modules": modules,
        "total_tests": sum(m["total"] for m in modules.values()),
        "total_passed": sum(m["passed"] for m in modules.values()),
        "total_score": round(total_score, 2),
    }


def format_report(scores, identity):
    """Build a human-readable text report."""
    lines = [
        "=" * 64,
        "Score Report",
        "=" * 64,
        f"User ID : {identity.get('user_id') or '-'}",
        f"Name    : {identity.get('name') or '-'}",
        f"Time    : {identity.get('timestamp')}",
        "-" * 64,
        f"{'Module':<20}{'Passed':>10}{'Total':>10}{'Pass %':>12}{'Score':>12}",
    ]
    modules = scores.get("modules", {})
    if not modules:
        lines.append("No tests found.")
    for name, m in modules.items():
        lines.append(
            f"{name:<20}{m['passed']:>10}{m['total']:>10}"
            f"{m['pass_rate']:>11.2f}%{m['score']:>12.2f}"
        )
    lines.append("-" * 64)
    lines.append(
        f"Tests passed: {scores.get('total_passed', 0)} / "
        f"{scores.get('total_tests', 0)}"
    )
    lines.append(f"Total score : {scores.get('total_score', 0.0):.2f} / 100")
    lines.append("=" * 64)
    return "\n".join(lines)


def _sanitize(text):
    return re.sub(r"[^A-Za-z0-9_.-]", "_", text)


def save_report(report, output_dir):
    """Write the report as JSON into ``output_dir`` and return its path."""
    os.makedirs(output_dir, exist_ok=True)
    user_part = _sanitize(str(report["identity"].get("user_id") or "anonymous"))
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    path = os.path.join(output_dir, f"score_{user_part}_{stamp}.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
    return path


def run_scoring(user_id=None, name=None, output_dir=None,
                tests_dir=TESTS_DIR, stream=None):
    """Run all tests quietly, compute scores, print and optionally save.

    Returns a dict with keys ``identity``, ``scores`` and ``report_path``.
    """
    suite = build_suite(tests_dir)
    result = run_tests(suite, verbosity=0, stream=io.StringIO())
    scores = compute_scores(suite, result)

    identity = {
        "user_id": user_id,
        "name": name,
        "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
    }
    report = {"identity": identity, "scores": scores}

    out = stream if stream is not None else sys.stdout
    print(format_report(scores, identity), file=out)

    report_path = None
    if output_dir:
        report_path = save_report(report, output_dir)
        print(f"Report saved to: {report_path}", file=out)

    report["report_path"] = report_path
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Run tests and compute local module scores."
    )
    parser.add_argument("--user-id", default=None,
                        help="Employee ID or other user identifier.")
    parser.add_argument("--name", default=None, help="User name.")
    parser.add_argument("--output-dir", default=DEFAULT_OUTPUT_DIR,
                        help="Directory for JSON reports "
                             "(empty string disables saving).")
    parser.add_argument("--tests-dir", default=TESTS_DIR,
                        help="Directory containing test_*.py files.")
    args = parser.parse_args(argv)

    report = run_scoring(
        user_id=args.user_id,
        name=args.name,
        output_dir=args.output_dir or None,
        tests_dir=args.tests_dir,
    )
    total = report["scores"]["total_score"]
    return 0 if total >= 100.0 else 1


if __name__ == "__main__":
    sys.exit(main())
