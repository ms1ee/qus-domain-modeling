"""Local scoring script.

Runs the unit test module of each functional module, computes pass rates,
prints detailed and total scores, and archives the result as JSON under
the ``results/`` directory of the project.
"""

import datetime as _dt
import importlib
import json
import os
import sys
import unittest

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
_PROJECT_DIR = os.path.dirname(_SRC_DIR)
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)
if _PROJECT_DIR not in sys.path:
    sys.path.insert(0, _PROJECT_DIR)

# Functional modules and their test modules (tests/<name>.py).
# Each module carries an equal share of the total score.
FUNCTIONAL_MODULES = [
    ("numeric_comparator", "tests.test_compare_numbers"),
    ("conditional_filter", "tests.test_filter_data"),
    ("dynamic_adder", "tests.test_create_adder"),
    ("unique_list_extractor", "tests.test_extract_unique"),
    ("recursive_replacer", "tests.test_recursive_replace"),
    ("batch_mapper_replacer", "tests.test_batch_map_replace"),
]
TOTAL_POINTS = 100.0


def _run_module_tests(module_name):
    """Return (passed, total) for the given test module."""
    try:
        module = importlib.import_module(module_name)
    except ImportError:
        return 0, 0, "test module missing"

    suite = unittest.defaultTestLoader.loadTestsFromModule(module)
    total = suite.countTestCases()
    if total == 0:
        return 0, 0, "no test cases"
    result = unittest.TestResult()
    suite.run(result)
    failed = len(result.failures) + len(result.errors)
    passed = total - failed
    return passed, total, ""


def compute_scores():
    """Compute per-module scores. Returns a list of dict records and the total."""
    per_module_points = TOTAL_POINTS / len(FUNCTIONAL_MODULES)
    records = []
    total_score = 0.0
    for label, module_name in FUNCTIONAL_MODULES:
        passed, total, note = _run_module_tests(module_name)
        pass_rate = (passed / total) if total else 0.0
        score = round(pass_rate * per_module_points, 2)
        total_score += score
        records.append({
            "module": label,
            "test_module": module_name,
            "passed": passed,
            "total": total,
            "pass_rate": round(pass_rate, 4),
            "score": score,
            "note": note,
        })
    return records, round(total_score, 2)


def print_report(records, total_score, user_id, name):
    print("== Local Score Report ==")
    print(f"Submitter: {name} (ID: {user_id})")
    print("-" * 78)
    print(f"{'Module':<24}{'Passed/Total':>14}{'Pass rate':>12}{'Score':>10}  Note")
    print("-" * 78)
    for r in records:
        print(f"{r['module']:<24}{str(r['passed']) + '/' + str(r['total']):>14}"
              f"{r['pass_rate'] * 100:>11.1f}%{r['score']:>10.2f}  {r['note']}")
    print("-" * 78)
    print(f"{'TOTAL':<24}{'':>14}{'':>12}{total_score:>10.2f} / {TOTAL_POINTS:.0f}")
    print()


def archive_result(records, total_score, user_id, name):
    results_dir = os.path.join(_PROJECT_DIR, "results")
    os.makedirs(results_dir, exist_ok=True)
    timestamp = _dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_id = "".join(c if c.isalnum() or c in "-_" else "_" for c in str(user_id))
    path = os.path.join(results_dir, f"score_{safe_id}_{timestamp}.json")
    payload = {
        "user_id": user_id,
        "name": name,
        "timestamp": _dt.datetime.now().isoformat(timespec="seconds"),
        "modules": records,
        "total_score": total_score,
        "max_score": TOTAL_POINTS,
    }
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)
    return path


def run_score(user_id="anonymous", name="unknown"):
    """Run scoring, print the report and archive it. Returns the total score."""
    records, total_score = compute_scores()
    print_report(records, total_score, user_id, name)
    path = archive_result(records, total_score, user_id, name)
    print(f"Result archived to: {path}")
    return total_score


def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(description="Local scoring script.")
    parser.add_argument("--user-id", default="anonymous")
    parser.add_argument("--name", default="unknown")
    args = parser.parse_args(argv)
    run_score(args.user_id, args.name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
