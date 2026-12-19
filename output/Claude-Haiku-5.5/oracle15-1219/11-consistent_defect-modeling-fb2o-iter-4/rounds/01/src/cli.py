"""Command-line interface for the data processing and testing platform."""

import argparse
import json
import os
import sys
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Optional

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(PROJECT_ROOT, "src")
DEFAULT_TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")

from . import scorer  # noqa: E402
from . import utils  # noqa: E402


@dataclass
class Submission:
    submission_id: str
    submitted_at: str
    parameters: str
    employee_id: str
    name: str


def _ensure_import_paths() -> None:
    """Make project root and src/ importable for tests and modules."""
    for path in (SRC_DIR, PROJECT_ROOT):
        if path not in sys.path:
            sys.path.insert(0, path)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description="Run data processing functions' unit tests and produce a local score report.",
    )
    parser.add_argument("--employee-id", default="unknown", help="Employee ID of the submitter")
    parser.add_argument("--name", default="unknown", help="Name of the submitter")
    parser.add_argument("--tests-dir", default=DEFAULT_TESTS_DIR, help="Directory containing unit tests")
    parser.add_argument("--output", default=None, help="Optional path to write the JSON report")
    parser.add_argument("--demo", action="store_true", help="Print demonstration output of all functions first")
    return parser


def create_submission(args: argparse.Namespace) -> Submission:
    params = {
        "employee_id": args.employee_id,
        "name": args.name,
        "tests_dir": args.tests_dir,
        "output": args.output,
        "demo": args.demo,
    }
    return Submission(
        submission_id=uuid.uuid4().hex[:12],
        submitted_at=datetime.now(timezone.utc).isoformat(),
        parameters=json.dumps(params, sort_keys=True),
        employee_id=args.employee_id,
        name=args.name,
    )


def run_demo() -> None:
    """Exercise every data processing function and print the results."""
    print("Demo of data processing functions")
    print("-" * 40)
    print("compare_numbers(3, 5) =", utils.compare_numbers(3, 5))
    print("compare_numbers(5, 5) =", utils.compare_numbers(5, 5))
    print("compare_numbers(7, 5) =", utils.compare_numbers(7, 5))
    print("filter_data([1,2,3,4], even) =", utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))
    add10 = utils.create_adder(10)
    print("create_adder(10)(5) =", add10(5))
    print("extract_unique(['a','b','a','c']) =", utils.extract_unique(["a", "b", "a", "c"]))
    nested = {"x": [1, {"y": 1}], "z": 2}
    print("recursive_replace(nested, 1, 0) =", utils.recursive_replace(nested, 1, 0))
    print("batch_map_replace(['cat','dog'], {'cat':'feline'}) =",
          utils.batch_map_replace(["cat", "dog"], {"cat": "feline"}))
    print("-" * 40)


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    _ensure_import_paths()

    if not os.path.isdir(args.tests_dir):
        print(f"error: tests directory not found: {args.tests_dir}", file=sys.stderr)
        return 2

    submission = create_submission(args)

    print(f"Submission ID : {submission.submission_id}")
    print(f"Submitted at  : {submission.submitted_at}")
    print(f"Employee ID   : {submission.employee_id}")
    print(f"Name          : {submission.name}")
    print()

    if args.demo:
        run_demo()
        print()

    outcomes = scorer.run_tests(args.tests_dir)
    report = scorer.build_report(outcomes)
    print(scorer.format_report(report))

    if args.output:
        payload = {
            "submission": {
                "submission_id": submission.submission_id,
                "submitted_at": submission.submitted_at,
                "parameters": submission.parameters,
                "employee_id": submission.employee_id,
                "name": submission.name,
            },
            "report": report.to_dict(),
        }
        out_dir = os.path.dirname(os.path.abspath(args.output))
        os.makedirs(out_dir, exist_ok=True)
        with open(args.output, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2, ensure_ascii=False)
        print(f"\nJSON report written to {args.output}")

    return 0 if report.all_passed else 1
