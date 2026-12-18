"""Command-line interface for the data processing and testing platform.

Usage (from the project root):
    python -m src [run|demo|test] [--employee-id ID] [--name NAME]
                  [--format text|json] [--tests-dir DIR] [--archive-dir DIR]
"""

import argparse
import json
import os
import sys
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import List, Optional

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from src import scoring, utils  # noqa: E402

COMMANDS = ("run", "demo", "test")


@dataclass
class UserIdentity:
    """Identity of the person submitting the run."""

    employeeId: str
    name: str


@dataclass
class Submission:
    """Metadata describing one execution of the platform."""

    submissionId: str
    timestamp: datetime
    command: str
    identity: Optional[UserIdentity] = None

    def to_dict(self) -> dict:
        return {
            "submissionId": self.submissionId,
            "timestamp": self.timestamp.isoformat(),
            "command": self.command,
            "identity": asdict(self.identity) if self.identity else None,
        }


def run_demo() -> List[dict]:
    """Execute every data processing function on sample inputs."""
    samples: List[dict] = []

    def add(label, func):
        try:
            value = func()
        except Exception as exc:  # demo must never crash the CLI
            value = f"error: {type(exc).__name__}: {exc}"
        samples.append({"call": label, "result": value})

    add("compare_numbers(3, 5)", lambda: utils.compare_numbers(3, 5))
    add("compare_numbers(2.5, 2.5)", lambda: utils.compare_numbers(2.5, 2.5))
    add(
        "filter_data([1, 2, 3, 4, 5, 6], even)",
        lambda: utils.filter_data([1, 2, 3, 4, 5, 6], lambda x: x % 2 == 0),
    )
    add("create_adder(10)(5)", lambda: utils.create_adder(10)(5))
    add(
        "extract_unique(['a', 'b', 'a', 'c', 'b'])",
        lambda: utils.extract_unique(["a", "b", "a", "c", "b"]),
    )
    add(
        "recursive_replace({'k': [1, {'x': 1}]}, 1, 0)",
        lambda: utils.recursive_replace({"k": [1, {"x": 1}]}, 1, 0),
    )
    add(
        "batch_map_replace(['red', 'blue'], {'red': 'RED'})",
        lambda: utils.batch_map_replace(["red", "blue"], {"red": "RED"}),
    )
    return samples


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description="Data processing and automated testing platform.",
    )
    parser.add_argument(
        "command",
        nargs="?",
        default="run",
        choices=COMMANDS,
        help="run: demo + tests + score (default); demo: run function demo; test: run tests and score only",
    )
    parser.add_argument("--employee-id", default=None, help="Employee ID of the submitter")
    parser.add_argument("--name", default=None, help="Name of the submitter")
    parser.add_argument(
        "--format",
        dest="output_format",
        choices=scoring.OUTPUT_FORMATS,
        default="text",
        help="Output format (default: text)",
    )
    parser.add_argument(
        "--tests-dir",
        default=scoring.DEFAULT_TESTS_DIR,
        help="Directory containing unit tests (default: tests/ in project root)",
    )
    parser.add_argument(
        "--archive-dir",
        default=None,
        help="If given, store the JSON result of this run in this directory",
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    identity = None
    if args.employee_id or args.name:
        identity = UserIdentity(employeeId=args.employee_id or "", name=args.name or "")

    submission = Submission(
        submissionId=uuid.uuid4().hex,
        timestamp=datetime.now(timezone.utc),
        command=args.command,
        identity=identity,
    )

    demo_results: Optional[List[dict]] = None
    report = None

    if args.command in ("run", "demo"):
        demo_results = run_demo()
    if args.command in ("run", "test"):
        report = scoring.build_report(args.tests_dir, args.output_format)

    exit_code = 0
    if report is not None and report.totalScore < 100.0:
        exit_code = 1

    if args.output_format == "json":
        payload = {"submission": submission.to_dict()}
        if demo_results is not None:
            payload["demo"] = demo_results
        if report is not None:
            payload["report"] = report.to_dict()
        print(json.dumps(payload, indent=2, ensure_ascii=False, default=str))
    else:
        print(f"Submission ID: {submission.submissionId}")
        print(f"Timestamp:     {submission.timestamp.isoformat()}")
        print(f"Command:       {submission.command}")
        if identity is not None:
            print(f"Employee ID:   {identity.employeeId}")
            print(f"Name:          {identity.name}")
        print()
        if demo_results is not None:
            print("Function demo:")
            for item in demo_results:
                print(f"  {item['call']} -> {item['result']!r}")
            print()
        if report is not None:
            print(report.render())

    if args.archive_dir:
        os.makedirs(args.archive_dir, exist_ok=True)
        archive_payload = {"submission": submission.to_dict()}
        if demo_results is not None:
            archive_payload["demo"] = demo_results
        if report is not None:
            archive_payload["report"] = report.to_dict()
        path = os.path.join(args.archive_dir, f"{submission.submissionId}.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(archive_payload, fh, indent=2, ensure_ascii=False, default=str)
        print(f"Archived result to: {path}", file=sys.stderr)

    return exit_code
