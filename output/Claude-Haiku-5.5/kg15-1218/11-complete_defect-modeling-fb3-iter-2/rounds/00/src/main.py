"""Command-line entry point.

Examples:
    python -m src.main                       # demo + tests + scoring
    python -m src.main all --employee-id E001 --name "Alice"
    python -m src.main demo
    python -m src.main test -v
    python -m src.main score --employee-id E001 --name "Alice"
"""

import argparse
import os
import sys
from typing import List, Optional

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_THIS_DIR)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from src import utils  # noqa: E402
from src.scoring import (  # noqa: E402
    DEFAULT_REPORT_DIR,
    MODULES,
    TESTS_DIR,
    TestRun,
    build_report,
    run_all_tests,
    save_report,
    score_modules,
)
from src.submission import create_submission  # noqa: E402

COMMANDS = ("all", "demo", "test", "score")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="dataplatform",
        description="Localized data processing and automated testing platform.",
    )
    parser.add_argument(
        "command", nargs="?", default="all", choices=COMMANDS,
        help="all: demo, tests and scoring; demo: show function examples; "
             "test: run unit tests; score: compute and save the score report "
             "(default: all)",
    )
    parser.add_argument("--employee-id", dest="employee_id", default=None,
                        help="Employee ID of the submitter")
    parser.add_argument("--name", default=None, help="Name of the submitter")
    parser.add_argument("--report-dir", dest="report_dir", default=DEFAULT_REPORT_DIR,
                        help="Directory where score reports are saved")
    parser.add_argument("-v", "--verbose", action="store_true",
                        help="Verbose test output")
    return parser


def run_demo() -> None:
    print("== Data processing demo ==")
    print("compare_numbers(3, 5) =", utils.compare_numbers(3, 5))
    print("filter_data([1, 2, 3, 4], even) =",
          utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))
    add10 = utils.create_adder(10)
    print("create_adder(10)(5) =", add10(5))
    print("extract_unique([3, 1, 3, 2, 1]) =", utils.extract_unique([3, 1, 3, 2, 1]))
    print("recursive_replace({'a': [1, {'b': 1}]}, 1, 9) =",
          utils.recursive_replace({"a": [1, {"b": 1}]}, 1, 9))
    print("batch_map_replace(['red', 'blue'], {'red': 'RED', 'blue': 'BLUE'}) =",
          utils.batch_map_replace(["red", "blue"], {"red": "RED", "blue": "BLUE"}))


def run_tests(verbose: bool) -> int:
    print("== Unit tests ==")
    result = run_all_tests(TESTS_DIR, verbosity=2 if verbose else 1)
    return 0 if result.wasSuccessful() else 1


def run_score(args: argparse.Namespace, command: str) -> int:
    print("== Local scoring ==")
    run = TestRun.create(command=command)
    submission = create_submission(args.employee_id, args.name)
    scores = score_modules(MODULES, TESTS_DIR)
    report = build_report(run, scores, submission)

    header = f"{'Module':<22}{'Tests':>7}{'Passed':>8}{'Failed':>8}{'Skipped':>9}{'PassRate':>10}{'Score':>8}"
    print(header)
    print("-" * len(header))
    for s in scores:
        print(f"{s.module:<22}{s.total_tests:>7}{s.passed:>8}{s.failed:>8}"
              f"{s.skipped:>9}{s.pass_rate:>10.2%}{s.score:>8.2f}")
    print("-" * len(header))
    print(f"Total score: {report.total_score:.2f} / 100")
    if report.employee_id or report.name:
        print(f"Submitted by: {report.employee_id or 'anonymous'} / {report.name or 'anonymous'}")
    print(f"Run ID: {run.run_id}  Submission ID: {submission.submission_id}")
    path = save_report(report, args.report_dir)
    print(f"Report saved to: {path}")
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    command = args.command

    if command == "demo":
        run_demo()
        return 0
    if command == "test":
        return run_tests(args.verbose)
    if command == "score":
        return run_score(args, command)

    # command == "all"
    run_demo()
    print()
    tests_code = run_tests(args.verbose)
    print()
    run_score(args, command)
    return tests_code


if __name__ == "__main__":
    sys.exit(main())
