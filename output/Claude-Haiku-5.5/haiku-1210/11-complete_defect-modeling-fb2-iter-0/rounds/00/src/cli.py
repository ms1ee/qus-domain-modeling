"""Command-line interface for the data processing and testing platform."""

from __future__ import annotations

import argparse
import json
import sys
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import scoring
from . import utils

PLATFORM_NAME = "Localized Data Processing and Automated Testing Platform"
PLATFORM_VERSION = "1.0.0"
PROGRAM_NAME = "dataplatform"
SUPPORTED_COMMANDS = ["info", "demo", "test", "score", "run"]
DEFAULT_RESULTS_DIR = scoring.ROOT_DIR / "results"


@dataclass
class User:
    employeeId: str
    name: str


@dataclass
class Submission:
    submissionId: str
    timestamp: str


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def build_user(employee_id: Optional[str], name: Optional[str]) -> Optional[User]:
    """Return a User if any identity information was supplied, otherwise None."""
    if employee_id is None and name is None:
        return None
    return User(employeeId=employee_id or "", name=name or "")


def create_submission() -> Submission:
    return Submission(submissionId=uuid.uuid4().hex, timestamp=_now_iso())


def run_demo() -> Dict[str, Any]:
    """Execute every data processing function on sample data."""
    numbers = [5, 1, 3]
    records = [
        {"id": 1, "status": "ok", "tags": ["x", "y"]},
        {"id": 2, "status": "x", "tags": ["x"]},
    ]
    adder = utils.create_adder(10)
    return {
        "compare_numbers(1, 2)": utils.compare_numbers(1, 2),
        "compare_numbers(2, 2)": utils.compare_numbers(2, 2),
        "compare_numbers(3, 2)": utils.compare_numbers(3, 2),
        "filter_data(numbers, x > 2)": utils.filter_data(numbers, lambda x: x > 2),
        "create_adder(10)(5)": adder(5),
        "extract_unique(['a', 'b', 'a', 'c', 'b'])": utils.extract_unique(["a", "b", "a", "c", "b"]),
        "recursive_replace(records, 'x', 'y')": utils.recursive_replace(records, "x", "y"),
        "batch_map_replace(['cat', 'dog', 'fish'], map)": utils.batch_map_replace(
            ["cat", "dog", "fish"], {"cat": "feline", "dog": "canine"}
        ),
    }


def archive_submission(
    results_dir: Path,
    user: Optional[User],
    submission: Submission,
    report: dict,
) -> Path:
    """Write the submission and its score report as JSON in results_dir."""
    results_dir = Path(results_dir)
    results_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "platform": {"name": PLATFORM_NAME, "version": PLATFORM_VERSION},
        "user": asdict(user) if user else None,
        "submission": asdict(submission),
        "report": report,
    }
    path = results_dir / f"{submission.submissionId}.json"
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def _print_identity(user: Optional[User]) -> None:
    if user is not None:
        print(f"Submitted by: {user.name} ({user.employeeId})")


def _print_test_results(records: List[scoring.TestResult]) -> None:
    for rec in records:
        print(f"[{rec.status.upper():<7}] {rec.name} ({rec.durationMs} ms)")
        if rec.status in ("failed", "error") and rec.message:
            print(rec.message)
    passed = sum(1 for r in records if r.status == "passed")
    failed = sum(1 for r in records if r.status in ("failed", "error"))
    skipped = sum(1 for r in records if r.status == "skipped")
    print(f"\nSummary: {len(records)} run, {passed} passed, {failed} failed, {skipped} skipped")


def cmd_info(args: argparse.Namespace) -> int:
    print(f"Platform: {PLATFORM_NAME}")
    print(f"Version: {PLATFORM_VERSION}")
    print(f"Program: {PROGRAM_NAME}")
    print("Commands: " + ", ".join(SUPPORTED_COMMANDS))
    return 0


def cmd_demo(args: argparse.Namespace) -> int:
    print(json.dumps(run_demo(), indent=2, ensure_ascii=False, default=str))
    return 0


def cmd_test(args: argparse.Namespace) -> int:
    user = build_user(args.employee_id, args.name)
    _print_identity(user)
    records = scoring.run_tests()
    _print_test_results(records)
    failed = any(r.status in ("failed", "error") for r in records)
    return 1 if failed else 0


def _score_and_archive(args: argparse.Namespace, user: Optional[User]) -> dict:
    report = scoring.build_report(scoring.run_tests())
    print(scoring.format_report(report))
    if getattr(args, "output", None):
        Path(args.output).write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"Report written to: {args.output}")
    if not getattr(args, "no_archive", False):
        submission = create_submission()
        path = archive_submission(Path(args.results_dir), user, submission, report)
        print(f"Submission archived: {path}")
    return report


def cmd_score(args: argparse.Namespace) -> int:
    user = build_user(args.employee_id, args.name)
    _print_identity(user)
    _score_and_archive(args, user)
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    user = build_user(args.employee_id, args.name)
    _print_identity(user)
    print(json.dumps(run_demo(), indent=2, ensure_ascii=False, default=str))
    print()
    report = _score_and_archive(args, user)
    has_failures = any(m["failed"] or m["errors"] for m in report["modules"])
    return 1 if has_failures else 0


def _add_identity_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--employee-id", dest="employee_id", default=None,
                        help="Employee ID of the submitter")
    parser.add_argument("--name", dest="name", default=None,
                        help="Name of the submitter")


def _add_archive_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--results-dir", dest="results_dir", default=str(DEFAULT_RESULTS_DIR),
                        help="Directory where submission archives are written")
    parser.add_argument("--no-archive", dest="no_archive", action="store_true",
                        help="Do not archive the submission")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=PROGRAM_NAME,
        description=f"{PLATFORM_NAME} - run data processing functions and automated tests.",
    )
    parser.add_argument("--version", action="version", version=f"{PROGRAM_NAME} {PLATFORM_VERSION}")
    sub = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")

    sub.add_parser("info", help="Show platform information")
    sub.add_parser("demo", help="Run all data processing functions on sample data")

    p_test = sub.add_parser("test", help="Run all unit tests")
    _add_identity_args(p_test)
    p_test.set_defaults(func=cmd_test)

    p_score = sub.add_parser("score", help="Run tests and produce a score report")
    _add_identity_args(p_score)
    _add_archive_args(p_score)
    p_score.add_argument("--output", default=None, help="Write the JSON score report to this file")
    p_score.set_defaults(func=cmd_score)

    p_run = sub.add_parser("run", help="Run demo, all tests and scoring in one step")
    _add_identity_args(p_run)
    _add_archive_args(p_run)
    p_run.add_argument("--output", default=None, help="Write the JSON score report to this file")
    p_run.set_defaults(func=cmd_run)

    p_info = sub.choices["info"]
    p_info.set_defaults(func=cmd_info)
    sub.choices["demo"].set_defaults(func=cmd_demo)
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not hasattr(args, "func"):
        parser.print_help()
        return 0
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
