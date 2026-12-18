"""Command-line interface for the DataOps Local Platform.

Usage (from the project root):
    python -m src [--employee-id ID] [--name NAME] [--output FILE] [--demo]
"""

import argparse
import json
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

import scoring
import utils
from __init__ import PLATFORM_NAME, PLATFORM_VERSION


def build_parser():
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description=(
            f"{PLATFORM_NAME}: run data processing demos, unit tests and "
            "the local scoring script in one command."
        ),
    )
    parser.add_argument(
        "--version", action="version", version=f"{PLATFORM_NAME} {PLATFORM_VERSION}"
    )
    parser.add_argument("--employee-id", dest="employee_id", default=None,
                        help="employee ID of the submitter (for archiving)")
    parser.add_argument("--name", default=None, help="name of the submitter")
    parser.add_argument("--output", default=None,
                        help="path of a JSON file to archive the submission and score report")
    parser.add_argument("--tests-dir", dest="tests_dir", default=None,
                        help="directory containing test_*.py files (default: <root>/tests)")
    parser.add_argument("--demo", action="store_true",
                        help="print example outputs of every utility function first")
    return parser


def run_demo():
    """Print example usage of each utility function."""
    print("== Data processing demo ==")
    print("compare_numbers(3, 5) =", utils.compare_numbers(3, 5))
    print("filter_data([1,2,3,4], lambda x: x % 2 == 0) =",
          utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))
    add10 = utils.create_adder(10)
    print("create_adder(10)(5) =", add10(5))
    print("extract_unique([3,1,3,2,1]) =", utils.extract_unique([3, 1, 3, 2, 1]))
    print("recursive_replace({'a': [1, 2, {'b': 2}]}, 2, 20) =",
          utils.recursive_replace({"a": [1, 2, {"b": 2}]}, 2, 20))
    print("batch_map_replace(['cat', 'dog'], {'cat': 'feline', 'dog': 'canine'}) =",
          utils.batch_map_replace(["cat", "dog"], {"cat": "feline", "dog": "canine"}))
    print()


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    raw_args = list(argv) if argv is not None else sys.argv[1:]

    submission = {
        "submissionId": uuid.uuid4().hex[:12],
        "submittedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "arguments": " ".join(raw_args),
        "user": {"employeeId": args.employee_id, "name": args.name},
        "platform": {"name": PLATFORM_NAME, "version": PLATFORM_VERSION},
    }

    print(f"Submission ID: {submission['submissionId']}")
    if args.employee_id or args.name:
        print(f"Submitted by:  {args.name or '-'} (employee ID: {args.employee_id or '-'})")
    print()

    if args.demo:
        run_demo()

    report = scoring.generate_report(args.tests_dir)
    print(scoring.format_report(report))

    if args.output:
        archive = {"submission": submission, "report": report.to_dict()}
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(archive, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"\nArchived submission to {out_path}")

    return 0 if report.all_passed else 1
