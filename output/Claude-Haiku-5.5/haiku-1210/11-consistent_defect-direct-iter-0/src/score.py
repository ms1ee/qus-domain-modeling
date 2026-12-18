"""Local scoring script.

Discovers the unit tests under tests/, runs each test case individually,
groups the results by test module, and reports per-module pass rates and
an overall total score.

Usage:
    python src/score.py [--json OUTPUT_PATH]
"""

import argparse
import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT / "src"
TESTS_DIR = ROOT / "tests"


def _ensure_import_paths() -> None:
    """Make src/ and the project root importable for the tests."""
    for path in (str(ROOT), str(SRC_DIR)):
        if path not in sys.path:
            sys.path.insert(0, path)


def _iter_cases(suite):
    """Yield individual TestCase objects from a possibly nested suite."""
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _iter_cases(item)
        else:
            yield item


def _module_display_name(module_name: str) -> str:
    """Convert e.g. 'test_utils' into 'utils'."""
    if module_name.startswith("test_"):
        return module_name[len("test_"):]
    return module_name


def run_scoring(tests_dir: Path = TESTS_DIR) -> dict:
    """Run all tests and return a report dictionary.

    Report structure:
        {
            "modules": {
                module_name: {
                    "passed": int, "total": int,
                    "score": float, "failed_tests": [test_id, ...]
                }, ...
            },
            "passed": int, "total": int,
            "score": float
        }
    """
    _ensure_import_paths()
    tests_dir = Path(tests_dir)

    modules: dict = {}
    if tests_dir.is_dir():
        loader = unittest.TestLoader()
        suite = loader.discover(
            start_dir=str(tests_dir),
            pattern="test*.py",
            top_level_dir=str(tests_dir),
        )
        for case in _iter_cases(suite):
            module_name = _module_display_name(type(case).__module__.split(".")[-1])
            entry = modules.setdefault(
                module_name, {"passed": 0, "total": 0, "score": 0.0, "failed_tests": []}
            )
            result = unittest.TestResult()
            with redirect_stdout(io.StringIO()):
                case.run(result)
            succeeded = (
                result.testsRun == 1
                and result.wasSuccessful()
                and not result.skipped
            )
            entry["total"] += 1
            if succeeded:
                entry["passed"] += 1
            else:
                entry["failed_tests"].append(case.id())

    total_passed = 0
    total_tests = 0
    for entry in modules.values():
        entry["score"] = round(
            100.0 * entry["passed"] / entry["total"], 2
        ) if entry["total"] else 0.0
        total_passed += entry["passed"]
        total_tests += entry["total"]

    overall = round(100.0 * total_passed / total_tests, 2) if total_tests else 0.0
    return {
        "modules": dict(sorted(modules.items())),
        "passed": total_passed,
        "total": total_tests,
        "score": overall,
    }


def format_report(report: dict) -> str:
    """Render a scoring report as human-readable text."""
    lines = []
    lines.append("=" * 60)
    lines.append("Module test scores")
    lines.append("=" * 60)
    if not report["modules"]:
        lines.append("No tests were found.")
    for name, entry in report["modules"].items():
        lines.append(
            f"{name:<25} passed {entry['passed']:>3}/{entry['total']:<3} "
            f"pass rate {entry['score']:6.2f}%"
        )
        for test_id in entry["failed_tests"]:
            lines.append(f"    FAILED: {test_id}")
    lines.append("-" * 60)
    lines.append(
        f"Total passed: {report['passed']}/{report['total']}  "
        f"Total score: {report['score']:.2f}/100"
    )
    lines.append("=" * 60)
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Run tests and compute local scores.")
    parser.add_argument("--json", dest="json_path", default=None,
                        help="Optional path to write the report as JSON.")
    args = parser.parse_args(argv)

    report = run_scoring(TESTS_DIR)
    print(format_report(report))

    if args.json_path:
        out = Path(args.json_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(f"Report written to {out}")

    return 0 if report["total"] and report["passed"] == report["total"] else 1


if __name__ == "__main__":
    sys.exit(main())
