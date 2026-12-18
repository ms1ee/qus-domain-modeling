"""Command-line interface of the platform.

Usage (from the project root):

    python -m src demo  [--employee-id ID] [--name NAME]
    python -m src test  [--employee-id ID] [--name NAME]
    python -m src score [--employee-id ID] [--name NAME] [--format text|json] [--output PATH]
    python -m src all   [--employee-id ID] [--name NAME] [--format text|json]

Exit codes: 0 on success, 1 when unit tests fail, 2 on usage errors.
"""

import argparse
import json
import os
import re
import sys
from datetime import datetime

from . import utils
from .scoring import (
    ROOT_DIR,
    OUTPUT_FORMATS,
    render_report,
    run_scoring,
    run_tests,
    write_report,
)

DEFAULT_ARCHIVE_DIR = os.path.join(ROOT_DIR, "submissions")


def build_parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--employee-id", default="", help="employee ID of the submitter")
    common.add_argument("--name", default="", help="name of the submitter")
    common.add_argument(
        "--archive-dir",
        default=DEFAULT_ARCHIVE_DIR,
        help="directory where score submissions are archived",
    )

    score_args = argparse.ArgumentParser(add_help=False)
    score_args.add_argument("--format", choices=OUTPUT_FORMATS, default="text")

    parser = argparse.ArgumentParser(
        prog="python -m src",
        description="Localized data processing and automated testing platform.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser(
        "demo", parents=[common], help="run example calls of every processing function"
    )
    subparsers.add_parser("test", parents=[common], help="run all unit tests")

    score_parser = subparsers.add_parser(
        "score", parents=[common, score_args], help="run tests and produce a score report"
    )
    score_parser.add_argument("--output", default=None, help="also write the report to this file")

    subparsers.add_parser(
        "all",
        parents=[common, score_args],
        help="run demo, unit tests and scoring in one command",
    )
    return parser


def run_demo():
    """Print example results of every data processing function."""
    print("== Data Processing Demo ==")
    print("compare_numbers(3, 5)           =", utils.compare_numbers(3, 5))
    print("compare_numbers(5, 5)           =", utils.compare_numbers(5, 5))
    print("compare_numbers(7, 5)           =", utils.compare_numbers(7, 5))

    values = [1, -2, 3, -4, 5, -6]
    print("filter_data(values, x > 0)      =", utils.filter_data(values, lambda x: x > 0))

    add_ten = utils.create_adder(10)
    print("create_adder(10)(5)             =", add_ten(5))

    print("extract_unique([1,2,2,3,1,4])   =", utils.extract_unique([1, 2, 2, 3, 1, 4]))

    nested = {"a": [1, 2, {"b": 2}], "c": (2, 3)}
    print("recursive_replace(nested, 2, 9) =", utils.recursive_replace(nested, 2, 9))

    mapping = {"red": "R", "green": "G"}
    labels = ["red", "blue", ["green", "red"]]
    print("batch_map_replace(labels, map)  =", utils.batch_map_replace(labels, mapping))
    print()


def _safe_label(text):
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "_", text).strip("_")
    return cleaned or "anonymous"


def archive_submission(archive_dir, employee_id, name, report):
    """Archive the score report and submitter identity; return the folder path."""
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    label = _safe_label(f"{employee_id or 'anonymous'}_{name or 'anonymous'}")
    folder = os.path.join(archive_dir, f"{label}_{stamp}")
    os.makedirs(folder, exist_ok=True)

    write_report(report, os.path.join(folder, f"score_report.{report.outputFormat}"))

    identity = {
        "employeeId": employee_id or "",
        "name": name or "",
        "submittedAt": datetime.now().isoformat(timespec="seconds"),
    }
    with open(os.path.join(folder, "identity.json"), "w", encoding="utf-8") as handle:
        json.dump(identity, handle, indent=2, ensure_ascii=False)
    return folder


def run_tests_cli():
    """Run the unit tests with verbose output; return True if all passed."""
    result = run_tests(verbosity=2, stream=sys.stdout)
    print()
    print(
        f"Tests run: {result.testsRun}, failures: {len(result.failures)}, "
        f"errors: {len(result.errors)}, skipped: {len(result.skipped)}"
    )
    return result.wasSuccessful()


def run_score_cli(args):
    """Compute the score report, print it, write/archive it."""
    report = run_scoring(
        employee_id=args.employee_id,
        name=args.name,
        output_format=args.format,
    )
    print(render_report(report), end="")

    if args.output:
        write_report(report, args.output)
        print(f"Report written to: {args.output}")

    folder = archive_submission(args.archive_dir, args.employee_id, args.name, report)
    print(f"Submission archived to: {folder}")
    return report


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    exit_code = 0

    if args.command in ("demo", "all"):
        run_demo()

    if args.command in ("test", "all"):
        if not run_tests_cli():
            exit_code = 1

    if args.command in ("score", "all"):
        run_score_cli(args)

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
