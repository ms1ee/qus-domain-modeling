"""Local scoring script.

Runs every tests/test_*.py module, computes per-module pass rates and an
overall score (0-100) where each module has equal weight. Optionally writes
a JSON report archiving the submitter's identity and results.
"""

import datetime
import io
import json
import os
import sys
import unittest

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(ROOT_DIR, "src")
TESTS_DIR = os.path.join(ROOT_DIR, "tests")

if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)


def _discover_test_modules():
    """Return sorted list of test module file names in tests/."""
    if not os.path.isdir(TESTS_DIR):
        return []
    return sorted(
        f for f in os.listdir(TESTS_DIR)
        if f.startswith("test_") and f.endswith(".py")
    )


def _count_results(suite):
    """Run a suite silently and return (total, passed, failures_detail)."""
    stream = io.StringIO()
    runner = unittest.TextTestRunner(stream=stream, verbosity=0)
    result = runner.run(suite)
    total = result.testsRun
    failed = len(result.failures) + len(result.errors)
    passed = total - failed
    details = [
        {"test": str(test), "status": "failure" if test in dict(result.failures) else "error"}
        for test, _ in (result.failures + result.errors)
    ]
    return total, passed, details


def score_modules():
    """Compute per-module results.

    Returns a list of dicts: module, total, passed, pass_rate, details.
    """
    loader = unittest.defaultTestLoader
    modules = []
    for file_name in _discover_test_modules():
        module_name = file_name[:-3]
        try:
            suite = loader.loadTestsFromName(f"tests.{module_name}")
        except Exception as exc:  # import error -> module fails entirely
            modules.append({
                "module": module_name,
                "total": 1,
                "passed": 0,
                "pass_rate": 0.0,
                "details": [{"test": module_name, "status": f"load error: {exc}"}],
            })
            continue
        total, passed, details = _count_results(suite)
        if total == 0:
            continue
        modules.append({
            "module": module_name,
            "total": total,
            "passed": passed,
            "pass_rate": passed / total,
            "details": details,
        })
    return modules


def compute_total_score(modules):
    """Equal-weight average of module pass rates, scaled to 0-100."""
    if not modules:
        return 0.0
    return round(100.0 * sum(m["pass_rate"] for m in modules) / len(modules), 2)


def run_score(user_id=None, name=None, output=None):
    """Print the score report, optionally archive to JSON. Returns 0 on full pass."""
    modules = score_modules()
    total_score = compute_total_score(modules)

    print("-" * 60)
    print("Local Score Report")
    print(f"User ID : {user_id or '<not specified>'}")
    print(f"Name    : {name or '<not specified>'}")
    print("-" * 60)
    if not modules:
        print("No test modules found.")
    for m in modules:
        print(f"{m['module']:<30} passed {m['passed']}/{m['total']}  "
              f"pass rate {m['pass_rate'] * 100:6.2f}%")
        for d in m["details"]:
            print(f"    [{d['status']}] {d['test']}")
    print("-" * 60)
    print(f"Total score: {total_score} / 100")
    print("-" * 60)

    if output:
        report = {
            "user_id": user_id,
            "name": name,
            "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
            "total_score": total_score,
            "modules": modules,
        }
        with open(output, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2, ensure_ascii=False)
        print(f"Report archived to {output}")

    all_passed = bool(modules) and all(m["passed"] == m["total"] for m in modules)
    return 0 if all_passed else 1


if __name__ == "__main__":
    user = None
    person = None
    out = None
    args = sys.argv[1:]
    for i, arg in enumerate(args):
        if arg == "--user-id" and i + 1 < len(args):
            user = args[i + 1]
        elif arg == "--name" and i + 1 < len(args):
            person = args[i + 1]
        elif arg == "--output" and i + 1 < len(args):
            out = args[i + 1]
    sys.exit(run_score(user, person, out))
