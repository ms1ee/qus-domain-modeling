"""Command-line entry point.

Usage (from project root):
    python -m src.cli                       # demo + tests + score
    python -m src.cli test                  # run unit tests only
    python -m src.cli score --employee-id E001 --name "Alice" --format json
    python -m src.cli demo                  # show sample outputs
"""

import argparse
import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from src import PLATFORM_NAME, PLATFORM_VERSION  # noqa: E402
from src import scoring  # noqa: E402
from src.utils import (  # noqa: E402
    batch_map_replace,
    compare_numbers,
    create_adder,
    extract_unique,
    filter_data,
    recursive_replace,
)


def build_parser():
    parser = argparse.ArgumentParser(
        prog="python -m src.cli",
        description=f"{PLATFORM_NAME} v{PLATFORM_VERSION}: data processing and local testing.",
    )
    parser.add_argument(
        "command",
        nargs="?",
        default="run",
        choices=["run", "test", "score", "demo"],
        help="run: demo + tests + score (default); test: unit tests; "
             "score: scoring report; demo: sample outputs",
    )
    parser.add_argument("--employee-id", default=None, help="Employee ID for identity marking")
    parser.add_argument("--name", default=None, help="User name for identity marking")
    parser.add_argument("--format", dest="output_format", choices=["text", "json"], default="text",
                        help="Report output format (default: text)")
    parser.add_argument("--report-dir", default=None,
                        help="Directory to archive reports (default: <project>/reports)")
    parser.add_argument("--no-save", action="store_true", help="Do not archive the report")
    return parser


def build_submission(args):
    for label, value in (("--employee-id", args.employee_id), ("--name", args.name)):
        if value is not None and not value.strip():
            raise SystemExit(f"error: {label} must not be empty")
    return scoring.Submission(
        employee_id=(args.employee_id or "anonymous").strip(),
        user_name=(args.name or "anonymous").strip(),
    )


def cmd_demo():
    print(f"{PLATFORM_NAME} v{PLATFORM_VERSION} - demo")
    print("compare_numbers(3, 5)            ->", compare_numbers(3, 5))
    print("compare_numbers(5, 5)            ->", compare_numbers(5, 5))
    print("compare_numbers(7, 5)            ->", compare_numbers(7, 5))
    print("filter_data([1,2,3,4], even)     ->", filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))
    print("create_adder(10)(5)              ->", create_adder(10)(5))
    print("extract_unique([3,1,3,2,1])      ->", extract_unique([3, 1, 3, 2, 1]))
    nested = {"a": [1, {"b": 1}], "c": (1, 2)}
    print("recursive_replace(nested, 1, 9)  ->", recursive_replace(nested, 1, 9))
    print("batch_map_replace(['x','y'], m)  ->",
          batch_map_replace(["x", "y", "z"], {"x": "X", "y": "Y"}))
    return 0


def cmd_test():
    scores = scoring.run_all_tests()
    failed_any = False
    print("Unit test results:")
    for m in scores:
        status = "PASS" if m.tests_run and m.passed == m.tests_run else "FAIL"
        if status == "FAIL":
            failed_any = True
        line = f"  [{status}] {m.name:<28} {m.passed}/{m.tests_run}"
        if m.error:
            line += f"  ({m.error})"
        print(line)
    return 1 if failed_any else 0


def cmd_score(args):
    submission = build_submission(args)
    report = scoring.run_scoring(submission, output_format=args.output_format)
    print(scoring.format_report(report))
    if not args.no_save:
        report_dir = args.report_dir or os.path.join(_ROOT, "reports")
        path = scoring.save_report(report, report_dir)
        print(f"Report archived to: {path}")
    return 0 if report.total_score >= scoring.TOTAL_POINTS else 1


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "demo":
        return cmd_demo()
    if args.command == "test":
        return cmd_test()
    if args.command == "score":
        return cmd_score(args)
    # run: everything in sequence
    cmd_demo()
    print()
    test_code = cmd_test()
    print()
    score_code = cmd_score(args)
    return 0 if test_code == 0 and score_code == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
