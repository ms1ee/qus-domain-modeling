"""Local automated test runner and score reporting.

Runs the unit tests in the ``tests/`` directory, computes per-module pass
rates and an overall score, and optionally returns the result as a dict
suitable for JSON archiving.
"""

from __future__ import annotations

import io
import sys
import time
import unittest
from collections import OrderedDict
from pathlib import Path
from typing import Any, Dict, Iterator, Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent
TESTS_DIR = PROJECT_ROOT / "tests"

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def _iter_tests(suite: unittest.BaseTestSuite) -> Iterator[unittest.TestCase]:
    for item in suite:
        if isinstance(item, unittest.BaseTestSuite):
            yield from _iter_tests(item)
        else:
            yield item


def _module_name(test: unittest.TestCase) -> str:
    return type(test).__module__


def discover_tests(tests_dir: Optional[Path] = None) -> unittest.TestSuite:
    """Discover all unit tests under ``tests_dir`` (defaults to ``tests/``)."""
    directory = Path(tests_dir) if tests_dir else TESTS_DIR
    loader = unittest.TestLoader()
    return loader.discover(
        start_dir=str(directory),
        pattern="test*.py",
        top_level_dir=str(directory),
    )


def run_tests(tests_dir: Optional[Path] = None, verbosity: int = 1) -> Dict[str, Any]:
    """Run the test suite and return a structured score report.

    The returned dict contains:
      - ``modules``: per-module statistics (total, passed, failed, skipped, score)
      - ``total``: overall statistics
      - ``total_score``: overall score in percent (0-100)
      - ``duration_seconds``: elapsed run time
    """
    suite = discover_tests(tests_dir)
    all_tests = list(_iter_tests(suite))

    stream = io.StringIO()
    runner = unittest.TextTestRunner(stream=stream, verbosity=verbosity)
    start = time.perf_counter()
    result = runner.run(suite)
    duration = time.perf_counter() - start

    failed_ids = set()
    for test, _ in list(result.failures) + list(result.errors):
        failed_ids.add(id(test))
    skipped_ids = {id(test) for test, _ in result.skipped}

    modules: "OrderedDict[str, Dict[str, Any]]" = OrderedDict()
    for test in all_tests:
        name = _module_name(test)
        entry = modules.setdefault(
            name, {"total": 0, "passed": 0, "failed": 0, "skipped": 0, "score": 0.0}
        )
        entry["total"] += 1
        if id(test) in failed_ids:
            entry["failed"] += 1
        elif id(test) in skipped_ids:
            entry["skipped"] += 1
        else:
            entry["passed"] += 1

    for entry in modules.values():
        entry["score"] = round(
            100.0 * entry["passed"] / entry["total"], 2
        ) if entry["total"] else 0.0

    total = {"total": 0, "passed": 0, "failed": 0, "skipped": 0}
    for entry in modules.values():
        for key in total:
            total[key] += entry[key]

    total_score = round(100.0 * total["passed"] / total["total"], 2) if total["total"] else 0.0

    return {
        "modules": modules,
        "total": total,
        "total_score": total_score,
        "duration_seconds": round(duration, 4),
        "all_passed": not result.failures and not result.errors,
        "runner_output": stream.getvalue(),
    }


def format_report(report: Dict[str, Any]) -> str:
    """Render a score report as human-readable text."""
    lines = []
    lines.append("=" * 72)
    lines.append(f"{'Module':<44}{'Total':>7}{'Pass':>7}{'Fail':>7}{'Score':>9}")
    lines.append("-" * 72)
    for name, entry in report["modules"].items():
        lines.append(
            f"{name:<44}{entry['total']:>7}{entry['passed']:>7}"
            f"{entry['failed']:>7}{entry['score']:>8.2f}%"
        )
    lines.append("-" * 72)
    t = report["total"]
    lines.append(
        f"{'TOTAL':<44}{t['total']:>7}{t['passed']:>7}{t['failed']:>7}"
        f"{report['total_score']:>8.2f}%"
    )
    lines.append("=" * 72)
    lines.append(f"Total score: {report['total_score']:.2f} / 100")
    lines.append(f"Duration: {report['duration_seconds']:.4f}s")
    lines.append("RESULT: " + ("PASSED" if report["all_passed"] else "FAILED"))
    return "\n".join(lines)


def main(argv=None) -> int:
    """Run tests and print the score report. Returns 0 if all tests pass, else 1."""
    report = run_tests()
    print(format_report(report))
    return 0 if report["all_passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
