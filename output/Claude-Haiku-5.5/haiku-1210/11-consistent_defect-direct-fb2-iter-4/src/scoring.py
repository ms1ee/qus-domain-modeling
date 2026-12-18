"""Local scoring: runs unit tests per module and reports pass rates and scores."""

import datetime
import io
import json
import os
import sys
import unittest
from dataclasses import dataclass

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")

if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)


@dataclass
class ModuleScore:
    """Test statistics for a single functional module."""

    module: str
    total: int = 0
    passed: int = 0
    failed: int = 0
    errors: int = 0
    skipped: int = 0

    @property
    def pass_rate(self):
        return self.passed / self.total if self.total else 0.0

    @property
    def score(self):
        return round(self.pass_rate * 100, 2)


def discover_test_files(tests_dir=TESTS_DIR):
    """Return sorted names of test files matching ``test_*.py``."""
    if not os.path.isdir(tests_dir):
        return []
    return sorted(
        name
        for name in os.listdir(tests_dir)
        if name.startswith("test_") and name.endswith(".py")
    )


def module_name_from_test_file(test_file):
    """Map ``test_<module>.py`` to ``<module>``."""
    return test_file[len("test_"):-len(".py")]


def score_module(test_file, tests_dir=TESTS_DIR):
    """Run the tests in one test file and return a ModuleScore."""
    loader = unittest.TestLoader()
    suite = loader.discover(
        start_dir=tests_dir,
        pattern=test_file,
        top_level_dir=tests_dir,
    )
    stream = io.StringIO()
    result = unittest.TextTestRunner(stream=stream, verbosity=0).run(suite)

    total = result.testsRun
    failed = len(result.failures)
    errors = len(result.errors)
    skipped = len(result.skipped)
    passed = max(total - failed - errors - skipped, 0)
    return ModuleScore(
        module=module_name_from_test_file(test_file),
        total=total,
        passed=passed,
        failed=failed,
        errors=errors,
        skipped=skipped,
    )


def compute_scores(tests_dir=TESTS_DIR):
    """Compute a ModuleScore for every test file in ``tests_dir``."""
    return [score_module(f, tests_dir) for f in discover_test_files(tests_dir)]


def total_score(scores):
    """Overall score: passed tests over all tests, as a percentage."""
    total = sum(s.total for s in scores)
    passed = sum(s.passed for s in scores)
    return round(passed / total * 100, 2) if total else 0.0


def build_report(scores, identity):
    """Build a serializable report dictionary."""
    return {
        "identity": {
            "user_id": identity.get("user_id"),
            "name": identity.get("name"),
        },
        "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
        "modules": [
            {
                "module": s.module,
                "total": s.total,
                "passed": s.passed,
                "failed": s.failed,
                "errors": s.errors,
                "skipped": s.skipped,
                "pass_rate": round(s.pass_rate * 100, 2),
                "score": s.score,
            }
            for s in scores
        ],
        "total_tests": sum(s.total for s in scores),
        "total_passed": sum(s.passed for s in scores),
        "total_score": total_score(scores),
    }


def format_report(report):
    """Render a report dictionary as human-readable text."""
    identity = report["identity"]
    lines = [
        "=" * 60,
        "Local Score Report",
        "=" * 60,
        f"User ID   : {identity.get('user_id') or '-'}",
        f"Name      : {identity.get('name') or '-'}",
        f"Timestamp : {report['timestamp']}",
        "-" * 60,
        f"{'Module':<20}{'Total':>8}{'Passed':>8}{'Failed':>8}{'Errors':>8}{'Score':>10}",
    ]
    for m in report["modules"]:
        lines.append(
            f"{m['module']:<20}{m['total']:>8}{m['passed']:>8}"
            f"{m['failed']:>8}{m['errors']:>8}{m['score']:>9.2f}%"
        )
    if not report["modules"]:
        lines.append("No test modules found.")
    lines.extend(
        [
            "-" * 60,
            f"Tests passed : {report['total_passed']} / {report['total_tests']}",
            f"TOTAL SCORE  : {report['total_score']:.2f} / 100",
            "=" * 60,
        ]
    )
    return "\n".join(lines)


def write_archive(report, archive_dir):
    """Write the report as JSON into ``archive_dir``; return the file path."""
    os.makedirs(archive_dir, exist_ok=True)
    user = report["identity"].get("user_id") or "anonymous"
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    path = os.path.join(archive_dir, f"score_{user}_{stamp}.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
    return path


def run_scoring(identity=None, tests_dir=TESTS_DIR, archive_dir=None, out=None):
    """Run all module tests, print the report, optionally archive it.

    Returns the report dictionary.
    """
    out = out or sys.stdout
    identity = identity or {}
    scores = compute_scores(tests_dir)
    report = build_report(scores, identity)
    print(format_report(report), file=out)
    if archive_dir:
        path = write_archive(report, archive_dir)
        print(f"Report archived to: {path}", file=out)
    return report
