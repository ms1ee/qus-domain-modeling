"""Command-line interface for the Localized Data Processing Platform.

Usage examples:
    python -m src                         # run demo, tests and scoring
    python -m src --user-id E001 --name Alice test
    python -m src --user-id E001 --name Alice score
    python -m src demo
"""

import argparse
import json
import os
import sys
import uuid
from datetime import datetime
from typing import List, Optional

from src import PLATFORM_NAME, PLATFORM_VERSION, utils
from src.scoring import (
    PROJECT_ROOT,
    ScoreReport,
    format_report,
    generate_report,
    report_to_dict,
    run_tests,
)

DEFAULT_OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")
COMMANDS = ("demo", "test", "score", "all")
PASSING_SCORE = 100.0


def build_parser() -> argparse.ArgumentParser:
    """Create the argument parser."""
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description=f"{PLATFORM_NAME}: run data processing demos, unit tests and scoring.",
    )
    parser.add_argument("--user-id", default="anonymous",
                        help="employee ID of the submitting user")
    parser.add_argument("--name", default="anonymous",
                        help="name of the submitting user")
    parser.add_argument("--output-dir", default=DEFAULT_OUTPUT_DIR,
                        help="directory for submission records and score reports")
    parser.add_argument("--version", action="version",
                        version=f"{PLATFORM_NAME} {PLATFORM_VERSION}")
    subparsers = parser.add_subparsers(dest="command")
    subparsers.add_parser("demo", help="run demonstrations of all functions")
    subparsers.add_parser("test", help="run all unit tests")
    subparsers.add_parser("score", help="run tests and produce a score report")
    subparsers.add_parser("all", help="demo, tests and scoring (default)")
    return parser


def record_submission(output_dir: str, employee_id: str, name: str,
                      command: str, parameters: dict) -> dict:
    """Append a submission record to the archive (submissions.jsonl)."""
    os.makedirs(output_dir, exist_ok=True)
    submission = {
        "submissionId": uuid.uuid4().hex,
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "user": {"employeeId": employee_id, "name": name},
        "command": command,
        "parameters": json.dumps(parameters, sort_keys=True),
    }
    archive_path = os.path.join(output_dir, "submissions.jsonl")
    with open(archive_path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(submission) + "\n")
    return submission


def save_report(report: ScoreReport, output_dir: str, submission_id: str) -> str:
    """Save a score report as JSON and return the file path."""
    reports_dir = os.path.join(output_dir, "reports")
    os.makedirs(reports_dir, exist_ok=True)
    path = os.path.join(reports_dir, f"report_{submission_id}.json")
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(report_to_dict(report), handle, indent=2)
    return path


def run_demo() -> None:
    """Print demonstrations of every data processing function."""
    print("--- Data Processing Demo ---")
    print(f"compare_numbers(3, 5) = {utils.compare_numbers(3, 5)}")
    print(f"compare_numbers(5, 5) = {utils.compare_numbers(5, 5)}")
    print(f"compare_numbers(7, 5) = {utils.compare_numbers(7, 5)}")

    numbers = [1, 5, 8, 12, 3]
    print(f"filter_data({numbers}, x > 4) = "
          f"{utils.filter_data(numbers, lambda x: x > 4)}")

    add_ten = utils.create_adder(10)
    print(f"create_adder(10)(5) = {add_ten(5)}")

    values = ["a", "b", "a", "c", "b", "d"]
    print(f"extract_unique({values}) = {utils.extract_unique(values)}")

    config = {"host": "{env}", "nested": ["{env}", {"env": "{env}"}]}
    print(f"recursive_replace({config}, '{{env}}', 'prod') = "
          f"{utils.recursive_replace(config, '{env}', 'prod')}")

    labels = ["red", "crimson", "blue", "navy", "green"]
    mapping = {("red", "crimson"): "warm", ("blue", "navy"): "cool"}
    print(f"batch_map_replace({labels}, {mapping}) = "
          f"{utils.batch_map_replace(labels, mapping)}")


def run_tests_command() -> int:
    """Run tests, print per-test results and return an exit code."""
    outcomes = run_tests()
    for outcome in outcomes:
        status = "PASS" if outcome.passed else "FAIL"
        print(f"[{status}] {outcome.test_id}")
    failed = sum(1 for o in outcomes if not o.passed)
    print(f"Tests run: {len(outcomes)}, failed: {failed}")
    return 0 if failed == 0 else 1


def main(argv: Optional[List[str]] = None) -> int:
    """Entry point. Returns a process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)
    command = args.command or "all"

    submission = record_submission(
        args.output_dir,
        args.user_id,
        args.name,
        command,
        {"command": command, "output_dir": args.output_dir},
    )
    print(f"Submission {submission['submissionId']} "
          f"by {args.name} ({args.user_id}) at {submission['timestamp']}")

    exit_code = 0
    if command in ("demo", "all"):
        run_demo()

    if command == "test":
        exit_code = max(exit_code, run_tests_command())

    if command in ("score", "all"):
        if command == "all":
            exit_code = max(exit_code, run_tests_command())
        report = generate_report()
        print(format_report(report))
        path = save_report(report, args.output_dir, submission["submissionId"])
        print(f"Report saved to: {path}")
        if report.total_score < PASSING_SCORE:
            exit_code = max(exit_code, 1)

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
