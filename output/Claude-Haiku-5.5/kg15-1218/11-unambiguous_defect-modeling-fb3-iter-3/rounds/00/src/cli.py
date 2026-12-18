"""Command-line interface for the platform.

Usage:
    python -m src.cli [--employee-id ID] [--name NAME]
                      [--output-dir DIR] [--skip-demo] [--fail-under SCORE]
"""

import argparse
import json
import sys
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone

from .scoring import REPORTS_DIR, compute_report, format_report, write_report
from .utils import (
    batch_map_replace,
    compare_numbers,
    create_adder,
    extract_unique,
    filter_data,
    recursive_replace,
)


@dataclass
class Submission:
    submissionId: str
    submittedAt: str
    parameters: str


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src.cli",
        description="Run the data processing functions, the unit tests, "
                    "and the local scoring script in one command.",
    )
    parser.add_argument("--employee-id", dest="employee_id", default="UNKNOWN",
                        help="Employee ID used to identify the submission.")
    parser.add_argument("--name", default="UNKNOWN",
                        help="Name of the submitter.")
    parser.add_argument("--output-dir", dest="output_dir", default=REPORTS_DIR,
                        help="Directory where the JSON score report is saved.")
    parser.add_argument("--skip-demo", dest="skip_demo", action="store_true",
                        help="Skip the function demonstration step.")
    parser.add_argument("--fail-under", dest="fail_under", type=float, default=None,
                        help="Exit with status 1 if the total score is below this value.")
    return parser


def run_demo() -> bool:
    """Execute every data processing function with sample data and print results."""
    ok = True

    def show(label, func):
        nonlocal ok
        try:
            print(f"{label}: {func()}")
        except Exception as exc:  # demo should not crash the whole run
            ok = False
            print(f"{label}: ERROR {type(exc).__name__}: {exc}")

    print("-" * 64)
    print("FUNCTION DEMO")
    print("-" * 64)
    show("compare_numbers(3, 5)", lambda: compare_numbers(3, 5))
    show("compare_numbers(5, 5)", lambda: compare_numbers(5, 5))
    show("filter_data([1, 2, 3, 4], even)",
         lambda: filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))
    show("create_adder(10)(5)", lambda: create_adder(10)(5))
    show("extract_unique([3, 1, 3, 2, 1])", lambda: extract_unique([3, 1, 3, 2, 1]))
    show("recursive_replace({'a': [1, 'x', {'b': 'x'}]}, 'x', 'y')",
         lambda: recursive_replace({"a": [1, "x", {"b": "x"}]}, "x", "y"))
    show("batch_map_replace(['cat', 'dog'], {'cat': 'feline', 'dog': 'canine'})",
         lambda: batch_map_replace(["cat", "dog"], {"cat": "feline", "dog": "canine"}))
    print("-" * 64)
    return ok


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    params = json.dumps(vars(args), sort_keys=True)
    submission = Submission(
        submissionId=uuid.uuid4().hex,
        submittedAt=datetime.now(timezone.utc).isoformat(),
        parameters=params,
    )

    print(f"Submission {submission.submissionId}")
    print(f"Employee ID: {args.employee_id}  Name: {args.name}")
    print(f"Submitted at: {submission.submittedAt}")

    if not args.skip_demo:
        run_demo()

    report = compute_report(
        employee_id=args.employee_id,
        name=args.name,
        parameters=params,
        submission_id=submission.submissionId,
    )
    path = write_report(report, args.output_dir)

    print(format_report(report))
    print(f"Report saved to: {path}")

    if args.fail_under is not None and report.totalScore < args.fail_under:
        print(f"Total score {report.totalScore:.2f} is below {args.fail_under:.2f}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
