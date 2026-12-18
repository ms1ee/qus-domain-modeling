"""Command-line interface for the platform.

Usage (from the project root):
    python -m src [--employee-id ID] [--name NAME] [--report-file PATH] COMMAND

Commands:
    all    run demo, unit tests and score report (default)
    demo   run the data processing functions with sample data
    test   run all unit tests
    score  compute per-module pass rates and the total score
"""

from __future__ import annotations

import argparse
import json
import unittest
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from . import utils
from .models import PLATFORM, ExecutionRun, Submitter
from .scoring import (
    TESTS_DIR,
    compute_score_report,
    ensure_import_path,
    format_report,
)

COMMANDS = ("all", "demo", "test", "score")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description=f"{PLATFORM.name} v{PLATFORM.version} ({PLATFORM.runtime_language})",
    )
    parser.add_argument("--employee-id", dest="employee_id", default=None,
                        help="submitter employee ID (identity marking)")
    parser.add_argument("--name", dest="name", default=None,
                        help="submitter name (identity marking)")
    parser.add_argument("--report-file", dest="report_file", default=None,
                        help="write a JSON archive of this execution to PATH")
    subparsers = parser.add_subparsers(dest="command", metavar="COMMAND")
    subparsers.add_parser("all", help="run demo, tests and score (default)")
    subparsers.add_parser("demo", help="run the data processing functions with sample data")
    subparsers.add_parser("test", help="run all unit tests")
    subparsers.add_parser("score", help="compute pass rates and total score")
    parser.set_defaults(command="all")
    return parser


def build_submitter(args: argparse.Namespace) -> Optional[Submitter]:
    if args.employee_id is None and args.name is None:
        return None
    return Submitter(employee_id=args.employee_id or "N/A", name=args.name or "N/A")


def run_demo() -> None:
    """Print results of each data processing function on sample data."""
    print("--- Data processing demo ---")
    print(f"compare_numbers(3, 5)      -> {utils.compare_numbers(3, 5)}")
    print(f"compare_numbers(5, 5)      -> {utils.compare_numbers(5, 5)}")
    print(f"compare_numbers(7.5, 2)    -> {utils.compare_numbers(7.5, 2)}")

    records = [12, -3, 45, 0, 8, -1]
    print(f"filter_data({records}, x > 0) -> "
          f"{utils.filter_data(records, lambda x: x > 0)}")

    add10 = utils.create_adder(10)
    print(f"create_adder(10)(5)        -> {add10(5)}")

    ids = ["u1", "u2", "u1", "u3", "u2"]
    print(f"extract_unique({ids}) -> {utils.extract_unique(ids)}")

    config = {"host": "${HOST}", "paths": ["${HOME}/a", "${HOME}/b"], "port": 8080}
    print(f"recursive_replace(config) -> "
          f"{utils.recursive_replace(config, '${HOME}', '/home/user')}")

    labels = ["red", ["green", "blue"], {"c": "red"}]
    print(f"batch_map_replace(labels) -> "
          f"{utils.batch_map_replace(labels, {'red': 'RED', 'blue': 'BLUE'})}")


def run_tests() -> bool:
    """Run all unit tests in tests/ with verbose output. Returns True on success."""
    ensure_import_path()
    print("--- Unit tests ---")
    if not TESTS_DIR.is_dir():
        print(f"tests directory not found: {TESTS_DIR}")
        return False
    suite = unittest.TestLoader().discover(
        start_dir=str(TESTS_DIR), top_level_dir=str(TESTS_DIR)
    )
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return result.wasSuccessful()


def _json_default(obj):
    if isinstance(obj, datetime):
        return obj.isoformat()
    return str(obj)


def write_archive(path: Path, run: ExecutionRun) -> None:
    """Write the execution run as JSON for result archiving."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(_to_dict(run), fh, indent=2, ensure_ascii=False, default=_json_default)


def _to_dict(obj):
    """Convert dataclasses (possibly nested) to plain dicts."""
    from dataclasses import asdict, is_dataclass

    if is_dataclass(obj):
        return asdict(obj)
    return obj


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    command = args.command or "all"
    submitter = build_submitter(args)

    started_at = datetime.now()
    print(f"{PLATFORM.name} v{PLATFORM.version}")
    if submitter is not None:
        print(f"Submitted by: {submitter.name} ({submitter.employee_id})")
    print(f"Command: {command}")
    print()

    exit_code = 0
    report = None

    if command in ("demo", "all"):
        run_demo()
        print()

    if command in ("test", "all"):
        if not run_tests():
            exit_code = 1
        print()

    if command in ("score", "all"):
        report = compute_score_report(submitter=submitter)
        print(format_report(report))

    ended_at = datetime.now()
    status = "SUCCESS" if exit_code == 0 else "FAILED"
    run = ExecutionRun(
        started_at=started_at,
        ended_at=ended_at,
        status=status,
        report=report,
        submitter=submitter,
    )

    if args.report_file:
        write_archive(Path(args.report_file), run)
        print(f"Report archived to {args.report_file}")

    print(f"Status: {status}")
    return exit_code
