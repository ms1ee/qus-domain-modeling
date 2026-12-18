"""Local scoring: runs per-module unit tests and computes pass rates and scores."""

import io
import json
import os
import unittest
from datetime import datetime, timezone

MODULES = [
    "compare_numbers",
    "filter_data",
    "create_adder",
    "extract_unique",
    "recursive_replace",
    "batch_map_replace",
]

TOTAL_SCORE = 100.0
OUTPUT_FORMATS = ("text", "json")


def run_module_tests(tests_dir, module):
    """Run the unit tests of a single module (tests/test_<module>.py).

    Returns a dict with keys: moduleName, testsRun, passed, passRate, score, status.
    """
    pattern = f"test_{module}.py"
    path = os.path.join(tests_dir, pattern)
    per_module_weight = TOTAL_SCORE / len(MODULES)
    if not os.path.isfile(path):
        return {
            "moduleName": module,
            "testsRun": 0,
            "passed": 0,
            "passRate": 0.0,
            "score": 0.0,
            "status": "missing",
        }

    loader = unittest.TestLoader()
    suite = loader.discover(
        start_dir=tests_dir, pattern=pattern, top_level_dir=tests_dir
    )
    runner = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0)
    result = runner.run(suite)

    tests_run = result.testsRun
    not_passed = len(result.failures) + len(result.errors) + len(result.skipped)
    passed = max(tests_run - not_passed, 0)
    pass_rate = passed / tests_run if tests_run else 0.0
    score = pass_rate * per_module_weight
    status = "passed" if tests_run and passed == tests_run else "failed"
    return {
        "moduleName": module,
        "testsRun": tests_run,
        "passed": passed,
        "passRate": round(pass_rate, 4),
        "score": round(score, 2),
        "status": status,
    }


def build_report(project_root, employee_id=None, name=None):
    """Build the scoring report for all modules.

    Returns a dict with identity, generatedAt, totalScore and modules.
    """
    tests_dir = os.path.join(project_root, "tests")
    modules = [run_module_tests(tests_dir, module) for module in MODULES]
    total = round(sum(m["score"] for m in modules), 2)
    return {
        "identity": {"employeeId": employee_id, "name": name},
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "totalScore": total,
        "maxScore": TOTAL_SCORE,
        "modules": modules,
    }


def render_text(report):
    """Render the report as human-readable text."""
    identity = report.get("identity", {})
    lines = [
        "=" * 60,
        "Local Score Report",
        "=" * 60,
        f"Employee ID : {identity.get('employeeId') or '-'}",
        f"Name        : {identity.get('name') or '-'}",
        f"Generated   : {report['generatedAt']}",
        "-" * 60,
        f"{'Module':<22}{'Tests':>7}{'Passed':>8}{'PassRate':>10}{'Score':>9}  Status",
    ]
    for m in report["modules"]:
        lines.append(
            f"{m['moduleName']:<22}{m['testsRun']:>7}{m['passed']:>8}"
            f"{m['passRate'] * 100:>9.1f}%{m['score']:>9.2f}  {m['status']}"
        )
    lines.append("-" * 60)
    lines.append(f"Total Score: {report['totalScore']:.2f} / {report['maxScore']:.2f}")
    lines.append("=" * 60)
    return "\n".join(lines)


def render_json(report):
    """Render the report as JSON text."""
    return json.dumps(report, indent=2, ensure_ascii=False)


def write_report(report, fmt="text", output_path=None):
    """Render the report in the given format, write it to output_path if given,
    and return the rendered text.

    Raises ValueError for an unsupported format.
    """
    if fmt not in OUTPUT_FORMATS:
        raise ValueError(f"unsupported format: {fmt}")
    report = dict(report, outputFormat=fmt)
    text = render_text(report) if fmt == "text" else render_json(report)
    if output_path:
        directory = os.path.dirname(os.path.abspath(output_path))
        os.makedirs(directory, exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
    return text


def run_scoring(project_root, employee_id=None, name=None, fmt="text", output_path=None):
    """Compute the score report, write/return it, and return (report, text)."""
    report = build_report(project_root, employee_id, name)
    text = write_report(report, fmt, output_path)
    report["outputFormat"] = fmt
    return report, text
