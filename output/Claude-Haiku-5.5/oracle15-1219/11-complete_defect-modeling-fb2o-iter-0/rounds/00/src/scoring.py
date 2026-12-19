"""Local scoring script.

Runs the unit tests in the tests/ directory, groups the results by
functional module, and produces a score report with per-module pass rates,
per-module scores and a total score (out of 100). The report can be printed
as text or JSON and optionally written to a file. The submitter's identity
(employee ID and name) is recorded in the report.

Usage:
    python src/scoring.py --employee-id E001 --name "Alice" --format text
"""

import argparse
import datetime
import json
import os
import sys
import unittest

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")

for _path in (SRC_DIR, PROJECT_ROOT):
    if _path not in sys.path:
        sys.path.insert(0, _path)

MAX_SCORE = 100.0

# (function key used to attribute tests, human-readable module name)
MODULES = [
    ("compare_numbers", "Numeric Comparator"),
    ("filter_data", "Conditional Filter"),
    ("create_adder", "Dynamic Adder Generator"),
    ("extract_unique", "Unique List Extractor"),
    ("recursive_replace", "Recursive Replacer"),
    ("batch_map_replace", "Batch Mapper & Replacer"),
]


def _flatten(suite):
    """Yield every individual test case contained in a (nested) suite."""
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _flatten(item)
        else:
            yield item


def _normalize(text):
    return text.lower().replace("_", "")


def _match_module(test_id):
    """Return the module key a test belongs to, or None if unattributed."""
    normalized = _normalize(test_id)
    for key, _label in MODULES:
        if _normalize(key) in normalized:
            return key
    return None


def run_test_suite(tests_dir=TESTS_DIR):
    """Discover and run all tests. Returns (suite, result); suite is None if no tests dir."""
    if not os.path.isdir(tests_dir):
        return None, unittest.TestResult()
    loader = unittest.TestLoader()
    suite = loader.discover(
        start_dir=tests_dir, pattern="test*.py", top_level_dir=tests_dir
    )
    result = unittest.TestResult()
    suite.run(result)
    return suite, result


def compute_scores(suite, result):
    """Compute per-module statistics and scores from a finished test run."""
    failed_ids = {test.id() for test, _ in result.failures + result.errors}
    skipped_ids = {test.id() for test, _ in result.skipped}

    stats = {key: {"total": 0, "passed": 0} for key, _ in MODULES}
    unassigned = {"total": 0, "passed": 0}

    if suite is not None:
        for test in _flatten(suite):
            test_id = test.id()
            passed = test_id not in failed_ids and test_id not in skipped_ids
            key = _match_module(test_id)
            bucket = stats[key] if key is not None else unassigned
            bucket["total"] += 1
            if passed:
                bucket["passed"] += 1

    weight = MAX_SCORE / len(MODULES)
    modules = []
    total_score = 0.0
    for key, label in MODULES:
        total = stats[key]["total"]
        passed = stats[key]["passed"]
        pass_rate = passed / total if total else 0.0
        score = round(pass_rate * weight, 2)
        total_score += score
        modules.append(
            {
                "key": key,
                "module": label,
                "totalTests": total,
                "passedTests": passed,
                "passRate": round(pass_rate, 4),
                "score": score,
            }
        )

    return {
        "modules": modules,
        "unassignedTests": unassigned,
        "totalScore": round(total_score, 2),
        "maxScore": MAX_SCORE,
    }


def build_report(employee_id, name, command_arguments, suite, result):
    """Build the full score report as a dictionary."""
    report = {
        "generatedAt": datetime.datetime.now().isoformat(timespec="seconds"),
        "submitter": {"employeeId": employee_id, "name": name},
        "commandArguments": command_arguments,
    }
    report.update(compute_scores(suite, result))
    return report


def format_text(report):
    """Render the report as a human-readable text table."""
    submitter = report["submitter"]
    lines = [
        "=" * 72,
        "Score Report",
        "=" * 72,
        f"Generated at : {report['generatedAt']}",
        f"Employee ID  : {submitter['employeeId'] or '-'}",
        f"Name         : {submitter['name'] or '-'}",
        f"Command      : {report['commandArguments'] or '-'}",
        "-" * 72,
        f"{'Module':<28}{'Tests':>7}{'Passed':>8}{'PassRate':>10}{'Score':>10}",
        "-" * 72,
    ]
    for module in report["modules"]:
        lines.append(
            f"{module['module']:<28}{module['totalTests']:>7}"
            f"{module['passedTests']:>8}"
            f"{module['passRate'] * 100:>9.2f}%"
            f"{module['score']:>10.2f}"
        )
    unassigned = report["unassignedTests"]
    lines.append("-" * 72)
    lines.append(
        f"Unassigned tests: {unassigned['passed']}/{unassigned['total']} passed"
    )
    lines.append(
        f"Total score: {report['totalScore']:.2f} / {report['maxScore']:.2f}"
    )
    lines.append("=" * 72)
    return "\n".join(lines)


def format_json(report):
    return json.dumps(report, indent=2, ensure_ascii=False)


def run_scoring(employee_id=None, name=None, command_arguments="",
                tests_dir=TESTS_DIR):
    """Run tests and return the score report dictionary."""
    suite, result = run_test_suite(tests_dir)
    return build_report(employee_id, name, command_arguments, suite, result)


def add_identity_arguments(parser):
    """Add identity arguments shared by all sub-commands."""
    parser.add_argument("--employee-id", dest="employee_id", default=None,
                        help="Employee ID of the submitter")
    parser.add_argument("--name", dest="name", default=None,
                        help="Name of the submitter")


def add_report_arguments(parser):
    """Add report output arguments."""
    parser.add_argument("--format", dest="output_format",
                        choices=["text", "json"], default="text",
                        help="Report output format (default: text)")
    parser.add_argument("--output", dest="output", default=None,
                        help="Optional file path to write the report to")


def emit_report(report, output_format="text", output_path=None, stream=None):
    """Print the report and optionally write it to a file."""
    stream = stream or sys.stdout
    rendered = format_json(report) if output_format == "json" else format_text(report)
    print(rendered, file=stream)
    if output_path:
        directory = os.path.dirname(os.path.abspath(output_path))
        os.makedirs(directory, exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as handle:
            handle.write(format_json(report) + "\n")
        print(f"Report written to {output_path}", file=stream)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Run unit tests and produce a module-level score report."
    )
    add_identity_arguments(parser)
    add_report_arguments(parser)
    args = parser.parse_args(argv)

    command_arguments = " ".join(sys.argv[1:] if argv is None else argv)
    report = run_scoring(
        employee_id=args.employee_id,
        name=args.name,
        command_arguments=command_arguments,
    )
    emit_report(report, args.output_format, args.output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
