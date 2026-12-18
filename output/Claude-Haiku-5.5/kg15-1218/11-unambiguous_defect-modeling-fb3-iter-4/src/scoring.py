"""Local scoring script.

Runs the unit tests in the tests/ directory, groups the results by module,
computes pass rates and scores, and prints (and optionally saves) a report.
Each module receives an equal share of the 100-point total score.
"""

import argparse
import json
import sys
import unittest
from pathlib import Path

_SRC_DIR = str(Path(__file__).resolve().parent)
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from core import TESTS_DIR, UserIdentity, now_iso  # noqa: E402

MAX_TOTAL_SCORE = 100.0
TEST_PATTERN = "test_*.py"


def _flatten(suite):
    """Yield every individual test case contained in a (nested) suite."""
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _flatten(item)
        else:
            yield item


def _module_name_of(test):
    """Map a test case to its functional module name (e.g. test_utils -> utils)."""
    if type(test).__name__ == "_FailedTest":
        # Module failed to import; unittest stores the module name as the method name.
        module = str(getattr(test, "_testMethodName", "unknown"))
    else:
        module = type(test).__module__
    if module.startswith("test_"):
        module = module[len("test_"):]
    return module


def collect_module_stats(tests_dir=TESTS_DIR):
    """Run all tests and return {module_name: {"passed": int, "total": int}}."""
    tests_dir = Path(tests_dir)
    if not tests_dir.is_dir():
        raise FileNotFoundError(f"tests directory not found: {tests_dir}")

    loader = unittest.TestLoader()
    suite = loader.discover(
        start_dir=str(tests_dir),
        pattern=TEST_PATTERN,
        top_level_dir=str(tests_dir),
    )

    stats = {}
    for test in _flatten(suite):
        module = _module_name_of(test)
        result = unittest.TestResult()
        test.run(result)
        passed = result.wasSuccessful() and not result.skipped
        entry = stats.setdefault(module, {"passed": 0, "total": 0})
        entry["total"] += 1
        if passed:
            entry["passed"] += 1
    return stats


def build_report(stats, identity=None):
    """Build the score report dictionary from per-module statistics."""
    identity = identity or UserIdentity()
    modules = sorted(stats)
    weight = MAX_TOTAL_SCORE / len(modules) if modules else 0.0

    module_rows = []
    total_passed = 0
    total_cases = 0
    total_score = 0.0
    for module in modules:
        passed = stats[module]["passed"]
        total = stats[module]["total"]
        rate = passed / total if total else 0.0
        score = rate * weight
        total_score += score
        total_passed += passed
        total_cases += total
        module_rows.append({
            "moduleName": module,
            "passed": passed,
            "total": total,
            "passRate": round(rate, 4),
            "score": round(score, 2),
        })

    return {
        "employeeId": identity.employee_id,
        "name": identity.name,
        "generatedAt": now_iso(),
        "passRate": round(total_passed / total_cases, 4) if total_cases else 0.0,
        "totalScore": round(total_score, 2),
        "modules": module_rows,
    }


def is_perfect(report):
    """True when the report reaches the full total score."""
    return report["totalScore"] >= MAX_TOTAL_SCORE - 1e-6


def format_report(report):
    """Render a score report as human-readable text."""
    lines = [
        "=" * 64,
        "Local Score Report",
        f"Submitter : {report['name']} ({report['employeeId']})",
        f"Generated : {report['generatedAt']}",
        "-" * 64,
        f"{'Module':<20}{'Passed':>10}{'Total':>10}{'Pass Rate':>12}{'Score':>12}",
        "-" * 64,
    ]
    for row in report["modules"]:
        lines.append(
            f"{row['moduleName']:<20}{row['passed']:>10}{row['total']:>10}"
            f"{row['passRate'] * 100:>11.2f}%{row['score']:>12.2f}"
        )
    if not report["modules"]:
        lines.append("(no tests found)")
    lines.extend([
        "-" * 64,
        f"Overall pass rate : {report['passRate'] * 100:.2f}%",
        f"Total score       : {report['totalScore']:.2f} / {MAX_TOTAL_SCORE:.0f}",
        "=" * 64,
    ])
    return "\n".join(lines)


def generate_report(identity=None, tests_dir=TESTS_DIR, output=None):
    """Run the tests, build the report and optionally save it as JSON to output."""
    stats = collect_module_stats(tests_dir)
    report = build_report(stats, identity)
    if output:
        path = Path(output)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report


def main(argv=None):
    """Standalone entry point. Returns 0 on a perfect score, 1 otherwise, 2 on error."""
    parser = argparse.ArgumentParser(description="Run tests and produce a local score report.")
    parser.add_argument("--employee-id", default="UNKNOWN", help="Employee ID of the submitter")
    parser.add_argument("--name", default="UNKNOWN", help="Name of the submitter")
    parser.add_argument("--output", default=None, help="Optional path to save the report as JSON")
    args = parser.parse_args(argv)

    identity = UserIdentity(employee_id=args.employee_id, name=args.name)
    try:
        report = generate_report(identity, output=args.output)
    except FileNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(format_report(report))
    return 0 if is_perfect(report) else 1


if __name__ == "__main__":
    sys.exit(main())
