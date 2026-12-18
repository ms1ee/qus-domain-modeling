"""Command-line interface for the platform.

Usage:
    python -m src demo
    python -m src test [-v LEVEL]
    python -m src score [--employee-id ID] [--name NAME] [--output PATH]
    python -m src all [--employee-id ID] [--name NAME] [--output PATH]
"""

import argparse
import unittest

from . import PLATFORM_NAME, __version__, scoring, utils


def _print_header(employee_id, name):
    print(f"{PLATFORM_NAME} v{__version__}")
    print(f"User: {name or '-'} (employee ID: {employee_id or '-'})")


def cmd_demo(args):
    print("== Data processing demo ==")
    print("compare_numbers(3, 5)      =", utils.compare_numbers(3, 5))
    print("compare_numbers(5, 5)      =", utils.compare_numbers(5, 5))
    print("compare_numbers(7, 5)      =", utils.compare_numbers(7, 5))
    is_even = lambda x: x % 2 == 0
    print("filter_data([1..6], even)  =", utils.filter_data([1, 2, 3, 4, 5, 6], is_even))
    add10 = utils.create_adder(10)
    print("create_adder(10)(5)        =", add10(5))
    print("extract_unique([1,2,2,3])  =", utils.extract_unique([1, 2, 2, 3]))
    print("recursive_replace(...)     =", utils.recursive_replace(
        {"a": [1, "x", {"b": "x"}], "c": "x"}, "x", "y"))
    print("batch_map_replace(...)     =", utils.batch_map_replace(
        ["cat", "dog", "bird"], {"cat": "kitten", "dog": "puppy"}))
    return 0


def cmd_test(args):
    suite = scoring.build_suite()
    if suite.countTestCases() == 0:
        print("No tests found in", scoring.TESTS_DIR)
        return 1
    scoring.ensure_import_path()
    result = unittest.TextTestRunner(verbosity=args.verbosity).run(suite)
    return 0 if result.wasSuccessful() else 1


def _print_score(report):
    print("== Local score report ==")
    print(f"Submission ID : {report['submission']['submissionId']}")
    print(f"Generated at  : {report['generatedAt']}")
    print(f"Tests run     : {report['testsRun']}  failed: {report['testsFailed']}")
    print(f"{'Module':<24}{'Tests':>8}{'Passed':>8}{'Pass rate':>12}{'Score':>10}")
    for module in report["modules"]:
        print(f"{module['name']:<24}{module['totalTests']:>8}{module['passedTests']:>8}"
              f"{module['passRate'] * 100:>11.2f}%{module['score']:>10.2f}")
    if report["failedTests"]:
        print("Failed tests:")
        for test_id in report["failedTests"]:
            print("  -", test_id)
    if not report["modules"]:
        print("No tests were found; total score is 0.")
    print(f"TOTAL SCORE   : {report['totalScore']:.2f} / 100")
    if report.get("reportPath"):
        print(f"Report saved  : {report['reportPath']}")


def _run_score(args):
    output = args.output or scoring.default_report_path(args.employee_id)
    return scoring.run_scoring(
        employee_id=args.employee_id,
        name=args.name,
        output_path=output,
    )


def cmd_score(args):
    _print_header(args.employee_id, args.name)
    report = _run_score(args)
    _print_score(report)
    return 0


def cmd_all(args):
    _print_header(args.employee_id, args.name)
    print()
    cmd_demo(args)
    print()
    report = _run_score(args)
    _print_score(report)
    ok = report["testsRun"] > 0 and report["testsFailed"] == 0
    return 0 if ok else 1


def build_parser():
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description=f"{PLATFORM_NAME} v{__version__}",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    def add_identity(sub):
        sub.add_argument("--employee-id", "--id", dest="employee_id", default=None,
                         help="employee ID used to mark the submission")
        sub.add_argument("--name", default=None, help="user name used to mark the submission")

    subparsers.add_parser("demo", help="run a demonstration of all processing functions")

    test_parser = subparsers.add_parser("test", help="run all unit tests")
    test_parser.add_argument("-v", "--verbosity", type=int, choices=[0, 1, 2], default=2,
                             help="unittest verbosity level (default: 2)")

    score_parser = subparsers.add_parser("score", help="run tests and produce a score report")
    add_identity(score_parser)
    score_parser.add_argument("--output", default=None,
                              help="path of the JSON report (default: reports/score_<id>_<time>.json)")

    all_parser = subparsers.add_parser("all", help="run demo, tests and scoring in one step")
    add_identity(all_parser)
    all_parser.add_argument("--output", default=None,
                            help="path of the JSON report (default: reports/score_<id>_<time>.json)")

    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if getattr(args, "employee_id", None) is not None and not args.employee_id.strip():
        parser.error("--employee-id must not be empty")
    if getattr(args, "employee_id", None) is not None:
        args.employee_id = args.employee_id.strip()
    if getattr(args, "name", None) is not None:
        args.name = args.name.strip() or None

    handlers = {
        "demo": cmd_demo,
        "test": cmd_test,
        "score": cmd_score,
        "all": cmd_all,
    }
    return handlers[args.command](args)


if __name__ == "__main__":
    raise SystemExit(main())
