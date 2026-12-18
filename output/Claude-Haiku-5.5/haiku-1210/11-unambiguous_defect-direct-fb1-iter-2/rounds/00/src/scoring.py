"""Local scoring: runs the unit tests in tests/ and reports per-module scores.

Each test module (tests/test_<name>.py) is treated as one functional module.
Module score = 100 * passed / total. Total score = mean of module scores.
"""

import argparse
import datetime
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS_DIR = os.path.join(ROOT, "tests")


def _ensure_paths():
    for path in (ROOT, TESTS_DIR):
        if path not in sys.path:
            sys.path.insert(0, path)


def _iter_tests(suite):
    """Flatten a (possibly nested) test suite into test cases."""
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _iter_tests(item)
        else:
            yield item


def _module_key(case):
    """Return the short module name a test case belongs to."""
    module = type(case).__module__
    if module.startswith("unittest"):
        # _FailedTest (import error) stores the module name as its method name.
        name = getattr(case, "_testMethodName", "unknown")
    else:
        name = module
    name = name.split(".")[-1]
    if name.startswith("test_"):
        name = name[len("test_"):]
    return name


def _discover_suite():
    _ensure_paths()
    loader = unittest.TestLoader()
    if not os.path.isdir(TESTS_DIR):
        return unittest.TestSuite()
    return loader.discover(start_dir=TESTS_DIR, pattern="test*.py",
                           top_level_dir=TESTS_DIR)


def run_scoring(user_id=None, user_name=None, output=None, stream=None):
    """Run all tests, print a score table and optionally write a JSON report.

    Returns:
        dict report with keys: user_id, user_name, timestamp, modules, total_score.
    """
    stream = stream or sys.stdout
    suite = _discover_suite()

    modules = {}
    for case in _iter_tests(suite):
        key = _module_key(case)
        stats = modules.setdefault(key, {"passed": 0, "total": 0, "failed_tests": []})
        result = unittest.TestResult()
        case.run(result)
        stats["total"] += 1
        ok = (not result.errors and not result.failures and not result.skipped
              and result.testsRun == 1)
        if ok:
            stats["passed"] += 1
        else:
            stats["failed_tests"].append(case.id())

    module_report = {}
    for name in sorted(modules):
        stats = modules[name]
        total = stats["total"]
        score = round(100.0 * stats["passed"] / total, 2) if total else 0.0
        module_report[name] = {
            "passed": stats["passed"],
            "total": total,
            "pass_rate": round(stats["passed"] / total, 4) if total else 0.0,
            "score": score,
            "failed_tests": stats["failed_tests"],
        }

    total_score = (round(sum(m["score"] for m in module_report.values())
                         / len(module_report), 2)
                   if module_report else 0.0)

    report = {
        "user_id": user_id,
        "user_name": user_name,
        "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
        "modules": module_report,
        "total_score": total_score,
    }

    _print_report(report, stream)

    if output:
        directory = os.path.dirname(os.path.abspath(output))
        os.makedirs(directory, exist_ok=True)
        with open(output, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2, ensure_ascii=False)
        print(f"Report written to: {output}", file=stream)

    return report


def _print_report(report, stream):
    print("=" * 64, file=stream)
    print("Local Score Report", file=stream)
    print(f"User ID  : {report['user_id'] or '-'}", file=stream)
    print(f"User Name: {report['user_name'] or '-'}", file=stream)
    print(f"Time     : {report['timestamp']}", file=stream)
    print("-" * 64, file=stream)
    print(f"{'Module':<20}{'Passed':>10}{'Total':>10}{'Pass Rate':>12}{'Score':>12}",
          file=stream)
    for name, info in report["modules"].items():
        print(f"{name:<20}{info['passed']:>10}{info['total']:>10}"
              f"{info['pass_rate'] * 100:>11.2f}%{info['score']:>12.2f}", file=stream)
        for failed in info["failed_tests"]:
            print(f"    FAILED: {failed}", file=stream)
    print("-" * 64, file=stream)
    print(f"Total Score: {report['total_score']:.2f} / 100", file=stream)
    print("=" * 64, file=stream)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run tests and produce a local score.")
    parser.add_argument("--user-id", dest="user_id", default=None)
    parser.add_argument("--name", dest="user_name", default=None)
    parser.add_argument("--output", default=None, help="Path to write JSON report")
    args = parser.parse_args(argv)
    report = run_scoring(args.user_id, args.user_name, args.output)
    all_passed = all(m["passed"] == m["total"] for m in report["modules"].values())
    return 0 if report["modules"] and all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
