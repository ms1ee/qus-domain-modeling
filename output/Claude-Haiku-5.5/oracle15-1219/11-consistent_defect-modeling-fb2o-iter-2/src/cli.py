"""Command-line interface of the platform."""

import argparse
import json
import os
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence

from src.platform_info import PLATFORM_NAME, PLATFORM_VERSION
from src.scoring import PROJECT_ROOT, SCORING_VERSION, ScoringScript, format_report
from src.utils import (
    batch_map_replace,
    compare_numbers,
    create_adder,
    extract_unique,
    filter_data,
    recursive_replace,
)

DEFAULT_OUTPUT_DIR = os.path.join(PROJECT_ROOT, "reports")
EXECUTION_LOG_NAME = "execution_log.jsonl"

COMMANDS = {
    "all": "Run the function demo, all unit tests and the scoring, then archive the report",
    "demo": "Run a demonstration of every data processing function",
    "test": "Run all unit tests and print pass rates and scores",
    "score": "Run all unit tests and archive a scored, identity-tagged report",
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _add_common_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--employee-id", default="unknown", help="Employee ID of the submitter")
    parser.add_argument("--name", default="anonymous", help="Name of the submitter")
    parser.add_argument(
        "--output-dir",
        default=DEFAULT_OUTPUT_DIR,
        help="Directory where reports and the execution log are written",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="dpt",
        description=f"{PLATFORM_NAME} v{PLATFORM_VERSION}",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {PLATFORM_VERSION}")
    subparsers = parser.add_subparsers(dest="command", metavar="COMMAND")
    for name, help_text in COMMANDS.items():
        sub = subparsers.add_parser(name, help=help_text, description=help_text)
        _add_common_options(sub)
    return parser


def run_demo() -> None:
    """Print examples of every data processing function."""
    print("== Numeric Comparator ==")
    print(f"compare_numbers(1, 2)  = {compare_numbers(1, 2)}")
    print(f"compare_numbers(2, 2)  = {compare_numbers(2, 2)}")
    print(f"compare_numbers(3.5, 2) = {compare_numbers(3.5, 2)}")

    print("== Conditional Filter ==")
    print(f"filter_data([1..10], x % 2 == 0) = {filter_data(list(range(1, 11)), lambda x: x % 2 == 0)}")

    print("== Dynamic Adder Generator ==")
    add_five = create_adder(5)
    print(f"create_adder(5)(10) = {add_five(10)}")

    print("== Unique List Extractor ==")
    print(f"extract_unique(['a','b','a','c','b','d']) = {extract_unique(['a', 'b', 'a', 'c', 'b', 'd'])}")

    print("== Recursive Replacer ==")
    config = {"host": "${HOST}", "ports": ["${PORT}", 80], "nested": {"name": "${HOST}"}}
    print(f"recursive_replace(config, '${{HOST}}', 'localhost') = "
          f"{recursive_replace(config, '${HOST}', 'localhost')}")

    print("== Batch Mapper & Replacer ==")
    labels = ["red", "green", "blue", "red"]
    print(f"batch_map_replace(labels, {{'red': 'R', 'blue': 'B'}}) = "
          f"{batch_map_replace(labels, {'red': 'R', 'blue': 'B'})}")


def _identity(args: argparse.Namespace) -> Dict[str, str]:
    return {"employeeId": args.employee_id, "name": args.name}


def _append_execution_log(output_dir: str, record: Dict[str, Any]) -> None:
    os.makedirs(output_dir, exist_ok=True)
    path = os.path.join(output_dir, EXECUTION_LOG_NAME)
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def run_scoring(args: argparse.Namespace, command: str) -> int:
    """Run the scoring workflow, optionally archive the report, return an exit code."""
    started_at = _now_iso()
    execution_id = uuid.uuid4().hex
    scorer = ScoringScript(version=SCORING_VERSION)
    report = scorer.score_all()

    print(format_report(report))

    if command in ("score", "all"):
        submission_id = uuid.uuid4().hex
        payload_extra = {
            "platform": {"name": PLATFORM_NAME, "version": PLATFORM_VERSION},
            "user": _identity(args),
            "submission": {"submissionId": submission_id, "submittedAt": _now_iso()},
            "execution": {"executionId": execution_id, "command": command, "startedAt": started_at},
            "scoringScript": {"scriptPath": scorer.script_path, "version": scorer.version},
        }
        report_path = os.path.join(args.output_dir, f"report_{submission_id}.json")
        saved = scorer.write_report(report, report_path, payload_extra)
        print(f"Report archived to: {saved}")

    _append_execution_log(
        args.output_dir,
        {
            "executionId": execution_id,
            "command": command,
            "startedAt": started_at,
            "user": _identity(args),
            "totalScore": report.total_score,
        },
    )
    return 0 if report.all_passed() else 1


def dispatch(command: str, args: argparse.Namespace) -> int:
    if command == "demo":
        run_demo()
        return 0
    if command == "test":
        return run_scoring(args, "test")
    if command == "score":
        return run_scoring(args, "score")
    if command == "all":
        run_demo()
        print()
        return run_scoring(args, "all")
    raise ValueError(f"unknown command: {command}")


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    command = args.command or "all"
    if not hasattr(args, "output_dir"):
        # Default invocation without a subcommand.
        _add_common_options(parser)
        args = parser.parse_args(list(argv) if argv is not None else [])
    return dispatch(command, args)


if __name__ == "__main__":
    import sys

    sys.exit(main())
