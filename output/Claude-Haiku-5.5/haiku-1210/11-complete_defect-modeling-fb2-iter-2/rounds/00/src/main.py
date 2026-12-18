"""Command-line entry point for the data processing platform.

Usage examples:
    python -m src.main demo
    python -m src.main score [--output reports/score.json]
    python -m src.main run --employee-id E001 --name "Alice" [--archive-dir submissions]
"""

import argparse
import json
import platform
import re
import sys
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import List, Optional

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src import PLATFORM_NAME, PLATFORM_VERSION  # noqa: E402
from src import utils  # noqa: E402
from src.scoring import format_report, generate_report, report_to_dict, write_report  # noqa: E402


@dataclass
class User:
    """Identity of the person making a submission."""

    employeeId: str
    name: str


@dataclass
class Submission:
    """A recorded platform run."""

    submittedAt: str
    parameters: str


def run_demo() -> List[str]:
    """Execute every data processing function on sample data and return output lines."""
    lines = [
        f"compare_numbers(3, 5) = {utils.compare_numbers(3, 5)}",
        f"compare_numbers(5, 5) = {utils.compare_numbers(5, 5)}",
        f"filter_data([1, 2, 3, 4, 5], lambda x: x % 2 == 0) = "
        f"{utils.filter_data([1, 2, 3, 4, 5], lambda x: x % 2 == 0)}",
        f"create_adder(10)(5) = {utils.create_adder(10)(5)}",
        f"extract_unique(['a', 'b', 'a', 'c', 'b']) = {utils.extract_unique(['a', 'b', 'a', 'c', 'b'])}",
        f"recursive_replace({{'k': [1, {{'v': 1}}]}}, 1, 0) = "
        f"{utils.recursive_replace({'k': [1, {'v': 1}]}, 1, 0)}",
        f"batch_map_replace(['cat', 'dog'], {{'cat': 'feline', 'dog': 'canine'}}) = "
        f"{utils.batch_map_replace(['cat', 'dog'], {'cat': 'feline', 'dog': 'canine'})}",
    ]
    return lines


def _safe_name(text: str) -> str:
    """Make a string safe for use within a file name."""
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "_", text).strip("_")
    return cleaned or "anonymous"


def archive_submission(user: User, parameters: dict, report, archive_dir: Path) -> Path:
    """Archive the submission and its score report as JSON; return the file path."""
    archive_dir = Path(archive_dir)
    archive_dir.mkdir(parents=True, exist_ok=True)
    now = datetime.now()
    submission = Submission(
        submittedAt=now.isoformat(timespec="seconds"),
        parameters=json.dumps(parameters, ensure_ascii=False, sort_keys=True),
    )
    payload = {
        "user": asdict(user),
        "submission": asdict(submission),
        "report": report_to_dict(report),
    }
    file_name = f"{_safe_name(user.employeeId)}_{now.strftime('%Y%m%d_%H%M%S')}.json"
    path = archive_dir / file_name
    with path.open("w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)
    return path


def _print_environment() -> None:
    print(f"{PLATFORM_NAME} v{PLATFORM_VERSION}")
    print(f"Python: {platform.python_version()} | OS: {platform.system()} {platform.release()}")
    print()


def cmd_demo(args: argparse.Namespace) -> int:
    _print_environment()
    print("=== Function Demo ===")
    for line in run_demo():
        print(line)
    return 0


def cmd_score(args: argparse.Namespace) -> int:
    _print_environment()
    report = generate_report()
    print(format_report(report))
    if args.output:
        path = write_report(report, Path(args.output))
        print(f"\nReport written to: {path}")
    return 0 if report.totalScore >= args.fail_under else 1


def cmd_run(args: argparse.Namespace) -> int:
    _print_environment()
    user = User(employeeId=args.employee_id.strip(), name=args.name.strip())
    print(f"Submitter: {user.name} ({user.employeeId})")
    print()
    if not args.skip_demo:
        print("=== Function Demo ===")
        for line in run_demo():
            print(line)
        print()
    report = generate_report()
    print(format_report(report))
    parameters = {
        "skip_demo": args.skip_demo,
        "fail_under": args.fail_under,
    }
    if not args.no_archive:
        path = archive_submission(user, parameters, report, Path(args.archive_dir))
        print(f"\nSubmission archived to: {path}")
    return 0 if report.totalScore >= args.fail_under else 1


def _non_empty(value: str) -> str:
    stripped = value.strip()
    if not stripped:
        raise argparse.ArgumentTypeError("value must not be empty")
    return stripped


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src.main",
        description=f"{PLATFORM_NAME} command-line interface.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_demo = sub.add_parser("demo", help="Run every processing function on sample data.")
    p_demo.set_defaults(func=cmd_demo)

    p_score = sub.add_parser("score", help="Run the unit tests and print the score report.")
    p_score.add_argument("--output", help="Optional path to write the JSON score report.")
    p_score.add_argument(
        "--fail-under", type=float, default=0.0,
        help="Exit with status 1 if the total score is below this value (default: 0).",
    )
    p_score.set_defaults(func=cmd_score)

    p_run = sub.add_parser(
        "run", help="Demo, test, score and archive a submission for a user."
    )
    p_run.add_argument("--employee-id", required=True, type=_non_empty, help="Employee ID.")
    p_run.add_argument("--name", required=True, type=_non_empty, help="Participant name.")
    p_run.add_argument("--archive-dir", default="submissions", help="Directory for archived results.")
    p_run.add_argument("--no-archive", action="store_true", help="Do not archive the submission.")
    p_run.add_argument("--skip-demo", action="store_true", help="Skip the function demo.")
    p_run.add_argument(
        "--fail-under", type=float, default=0.0,
        help="Exit with status 1 if the total score is below this value (default: 0).",
    )
    p_run.set_defaults(func=cmd_run)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
