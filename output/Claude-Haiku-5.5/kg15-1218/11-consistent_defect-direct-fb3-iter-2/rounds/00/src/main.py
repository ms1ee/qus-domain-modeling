"""Command-line entry point for the data processing and testing platform.

Sub-commands:
  demo   Run every data processing function on sample inputs.
  test   Run all unit tests in the tests/ directory.
  score  Run all unit tests, compute per-module pass rates and a total score,
         and archive the result together with the user identity.

Examples:
  python src/main.py demo
  python src/main.py test --user-id E1001 --name "Alice"
  python src/main.py score --user-id E1001 --name "Alice"
"""

import argparse
import getpass
import io
import json
import os
import sys
import unittest
from datetime import datetime

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(SRC_DIR)
TESTS_DIR = os.path.join(ROOT_DIR, "tests")
RESULTS_DIR = os.path.join(ROOT_DIR, "results")

if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import utils  # noqa: E402  (imported after sys.path adjustment)

TOTAL_SCORE = 100


def cmd_demo(args):
    """Run each data processing function on sample data and print results."""
    print("== Numeric Comparator ==")
    print("compare_numbers(1, 2) =", utils.compare_numbers(1, 2))
    print("compare_numbers(2, 2) =", utils.compare_numbers(2, 2))
    print("compare_numbers(3, 2) =", utils.compare_numbers(3, 2))

    print("\n== Conditional Filter ==")
    print("filter_data([1, 2, 3, 4], lambda x: x % 2 == 0) =",
          utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))

    print("\n== Dynamic Adder Generator ==")
    add5 = utils.create_adder(5)
    print("create_adder(5)(10) =", add5(10))

    print("\n== Unique List Extractor ==")
    print("extract_unique(['a', 'b', 'a', 'c']) =",
          utils.extract_unique(["a", "b", "a", "c"]))

    print("\n== Recursive Replacer ==")
    config = {"host": "$HOST", "ports": ["$HOST", 80], "nested": {"x": "$HOST"}}
    print("recursive_replace(config, '$HOST', 'localhost') =",
          utils.recursive_replace(config, "$HOST", "localhost"))

    print("\n== Batch Mapper & Replacer ==")
    labels = ["red", "green", "blue", "red"]
    print("batch_map_replace(labels, {'red': 'R', 'green': 'G'}) =",
          utils.batch_map_replace(labels, {"red": "R", "green": "G"}))
    return 0


def _discover_test_files():
    """Return sorted list of test file names (test_*.py) in the tests directory."""
    if not os.path.isdir(TESTS_DIR):
        return []
    return sorted(
        name for name in os.listdir(TESTS_DIR)
        if name.startswith("test_") and name.endswith(".py")
    )


def _run_suite(suite, verbosity=1, stream=None):
    stream = stream if stream is not None else sys.stdout
    runner = unittest.TextTestRunner(stream=stream, verbosity=verbosity)
    return runner.run(suite)


def _load_suite(pattern=None):
    loader = unittest.TestLoader()
    if not os.path.isdir(TESTS_DIR):
        return unittest.TestSuite()
    if pattern is None:
        return loader.discover(start_dir=TESTS_DIR, top_level_dir=TESTS_DIR)
    return loader.discover(start_dir=TESTS_DIR, pattern=pattern, top_level_dir=TESTS_DIR)


def cmd_test(args):
    """Run all unit tests and return 0 only if every test passes."""
    print_identity(args)
    suite = _load_suite()
    result = _run_suite(suite, verbosity=2)
    return 0 if result.wasSuccessful() else 1


def print_identity(args):
    user_id = getattr(args, "user_id", None)
    name = getattr(args, "name", None)
    if user_id or name:
        print(f"User ID: {user_id or '-'}  Name: {name or '-'}")


def evaluate_module(test_file):
    """Run tests for one test file and return (passed, total, failed_names)."""
    suite = _load_suite(pattern=test_file)
    buffer = io.StringIO()
    result = _run_suite(suite, verbosity=0, stream=buffer)
    total = result.testsRun
    failed = len(result.failures) + len(result.errors)
    passed = total - failed
    failed_names = [str(test) for test, _ in result.failures + result.errors]
    return passed, total, failed_names


def compute_scores(test_files):
    """Compute per-module scores. Each module carries an equal share of TOTAL_SCORE."""
    modules = []
    if not test_files:
        return modules
    weight = TOTAL_SCORE / len(test_files)
    for test_file in test_files:
        passed, total, failed_names = evaluate_module(test_file)
        rate = (passed / total) if total else 0.0
        modules.append({
            "module": test_file[len("test_"):-len(".py")],
            "test_file": test_file,
            "passed": passed,
            "total": total,
            "pass_rate": round(rate, 4),
            "score": round(rate * weight, 2),
            "max_score": round(weight, 2),
            "failed_tests": failed_names,
        })
    return modules


def save_report(report, output_dir):
    os.makedirs(output_dir, exist_ok=True)
    user = report["user_id"] or "anonymous"
    safe_user = "".join(c if c.isalnum() or c in "-_" else "_" for c in str(user))
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = os.path.join(output_dir, f"score_{safe_user}_{stamp}.json")
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2)
    return path


def cmd_score(args):
    """Run tests, print per-module and total scores, and archive the report."""
    user_id = args.user_id
    name = args.name
    if not user_id and not name and sys.stdin.isatty():
        try:
            user_id = input("Enter your employee ID (optional): ").strip() or None
            name = input("Enter your name (optional): ").strip() or None
        except EOFError:
            pass

    test_files = _discover_test_files()
    modules = compute_scores(test_files)
    total_score = round(sum(m["score"] for m in modules), 2)
    total_passed = sum(m["passed"] for m in modules)
    total_tests = sum(m["total"] for m in modules)

    report = {
        "user_id": user_id,
        "name": name,
        "submitted_by": getpass.getuser() if hasattr(os, "getuid") else None,
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "modules": modules,
        "total_passed": total_passed,
        "total_tests": total_tests,
        "total_score": total_score,
        "max_total_score": TOTAL_SCORE,
    }

    print("=" * 64)
    print("Local Score Report")
    print(f"User ID: {user_id or '-'}    Name: {name or '-'}")
    print("=" * 64)
    print(f"{'Module':<22}{'Passed/Total':>14}{'Rate':>10}{'Score':>12}")
    print("-" * 64)
    for m in modules:
        print(f"{m['module']:<22}{str(m['passed']) + '/' + str(m['total']):>14}"
              f"{m['pass_rate'] * 100:>9.1f}%{m['score']:>7.2f}/{m['max_score']:.2f}")
    print("-" * 64)
    print(f"{'TOTAL':<22}{str(total_passed) + '/' + str(total_tests):>14}"
          f"{'':>10}{total_score:>7.2f}/{TOTAL_SCORE:.2f}")
    print("=" * 64)

    failures = [t for m in modules for t in m["failed_tests"]]
    if failures:
        print("Failed tests:")
        for item in failures:
            print("  -", item)

    if not args.no_save:
        path = save_report(report, args.output_dir or RESULTS_DIR)
        print(f"Report saved to: {path}")

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if total_score == TOTAL_SCORE else 1


def build_parser():
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="Data processing and automated testing platform (CLI).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_demo = sub.add_parser("demo", help="Run all data processing functions on sample data.")
    p_demo.set_defaults(func=cmd_demo)

    p_test = sub.add_parser("test", help="Run all unit tests.")
    p_test.add_argument("--user-id", dest="user_id", help="Employee ID for identity marking.")
    p_test.add_argument("--name", help="User name for identity marking.")
    p_test.set_defaults(func=cmd_test)

    p_score = sub.add_parser("score", help="Run tests and output local score report.")
    p_score.add_argument("--user-id", dest="user_id", help="Employee ID for identity marking.")
    p_score.add_argument("--name", help="User name for identity marking.")
    p_score.add_argument("--output-dir", dest="output_dir",
                         help="Directory for archived JSON reports (default: results/).")
    p_score.add_argument("--no-save", action="store_true", help="Do not archive the report.")
    p_score.add_argument("--json", action="store_true", help="Also print the report as JSON.")
    p_score.set_defaults(func=cmd_score)

    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
