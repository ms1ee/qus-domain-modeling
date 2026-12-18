"""Local scoring: runs the unit tests in ``tests/``, computes per-module pass
rates and a total score, and produces text or JSON reports.
"""

import collections
import datetime
import io
import json
import os
import sys
import unittest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")
TOTAL_SCORE_WEIGHT = 100.0
SUPPORTED_FORMATS = ("text", "json")


def ensure_import_path():
    """Make sure the project root is importable (for ``src`` imports)."""
    if PROJECT_ROOT not in sys.path:
        sys.path.insert(0, PROJECT_ROOT)


def _flatten(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _flatten(item)
        else:
            yield item


def _module_display_name(module_name):
    short = module_name.split(".")[-1]
    if short.startswith("test_"):
        short = short[len("test_"):]
    return short


def collect_module_results(tests_dir=TESTS_DIR):
    """Run the tests and group the results by module.

    Returns an ordered dict: module name -> {"total": int, "passed": int}.
    """
    if not os.path.isdir(tests_dir):
        return collections.OrderedDict()

    ensure_import_path()
    loader = unittest.TestLoader()
    suite = loader.discover(
        start_dir=tests_dir, pattern="test_*.py", top_level_dir=tests_dir
    )

    groups = collections.OrderedDict()
    for case in _flatten(suite):
        groups.setdefault(case.__class__.__module__, []).append(case)

    results = collections.OrderedDict()
    for module_name, cases in groups.items():
        runner = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0)
        result = runner.run(unittest.TestSuite(cases))
        failed_ids = {t.id() for t, _ in result.failures}
        failed_ids |= {t.id() for t, _ in result.errors}
        failed_ids |= {t.id() for t, _ in result.skipped}
        total = result.testsRun
        passed = max(0, total - len(failed_ids))
        name = _module_display_name(module_name)
        if name in results:
            results[name]["total"] += total
            results[name]["passed"] += passed
        else:
            results[name] = {"total": total, "passed": passed}
    return results


def compute_scores(module_results, total_weight=TOTAL_SCORE_WEIGHT):
    """Compute per-module scores and the total score.

    Each module receives an equal share of ``total_weight``, multiplied by its
    pass rate. Returns (total_score, list_of_module_dicts).
    """
    if not module_results:
        return 0.0, []
    weight = total_weight / len(module_results)
    modules = []
    for name, res in module_results.items():
        total = res["total"]
        passed = res["passed"]
        rate = passed / total if total else 0.0
        modules.append(
            {
                "module": name,
                "total": total,
                "passed": passed,
                "passRate": round(rate, 4),
                "score": round(rate * weight, 2),
            }
        )
    total_score = round(sum(m["score"] for m in modules), 2)
    return total_score, modules


def generate_report(employee_id=None, name=None, tests_dir=TESTS_DIR,
                    output_format="text"):
    """Build a score report dictionary."""
    if output_format not in SUPPORTED_FORMATS:
        raise ValueError(f"Unsupported output format: {output_format}")
    module_results = collect_module_results(tests_dir)
    total_score, modules = compute_scores(module_results)
    return {
        "employeeId": employee_id or "anonymous",
        "name": name or "anonymous",
        "generatedAt": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "outputFormat": output_format,
        "totalScore": total_score,
        "modules": modules,
    }


def format_report(report, output_format=None):
    """Render a report as text or JSON."""
    fmt = output_format or report.get("outputFormat", "text")
    if fmt == "json":
        return json.dumps(report, indent=2, ensure_ascii=False)
    if fmt != "text":
        raise ValueError(f"Unsupported output format: {fmt}")

    lines = [
        "=" * 60,
        "Local Score Report",
        "=" * 60,
        f"Employee ID : {report['employeeId']}",
        f"Name        : {report['name']}",
        f"Generated At: {report['generatedAt']}",
        "-" * 60,
        f"{'Module':<24}{'Passed/Total':>14}{'Pass Rate':>12}{'Score':>10}",
        "-" * 60,
    ]
    if not report["modules"]:
        lines.append("No test modules found.")
    for m in report["modules"]:
        lines.append(
            f"{m['module']:<24}"
            f"{str(m['passed']) + '/' + str(m['total']):>14}"
            f"{m['passRate'] * 100:>11.2f}%"
            f"{m['score']:>10.2f}"
        )
    lines.append("-" * 60)
    lines.append(f"Total Score : {report['totalScore']:.2f} / {TOTAL_SCORE_WEIGHT:.0f}")
    lines.append("=" * 60)
    return "\n".join(lines)


def write_report(report, output_path, output_format=None):
    """Write the formatted report to ``output_path``."""
    directory = os.path.dirname(os.path.abspath(output_path))
    os.makedirs(directory, exist_ok=True)
    content = format_report(report, output_format)
    with open(output_path, "w", encoding="utf-8") as fh:
        fh.write(content + "\n")
    return output_path


def run_scoring(employee_id=None, name=None, output_format="text",
                output_path=None, tests_dir=TESTS_DIR):
    """Run the scoring workflow and return the report dictionary.

    If ``output_path`` is given, the report is also written to that file.
    """
    report = generate_report(employee_id, name, tests_dir, output_format)
    if output_path:
        write_report(report, output_path, output_format)
    return report
