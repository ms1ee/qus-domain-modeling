"""Command-line interface for the platform.

Usage (from the project root):
    python -m src                       # demo + tests + score (default)
    python -m src demo                  # run example calls of all functions
    python -m src test                  # run the unit tests
    python -m src score                 # run tests and print the score report
    python -m src --employee-id E001 --name "Alice" score --report out/score.json
"""

import argparse
import json
import sys
import unittest
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional

from . import scoring
from .utils import (
    batch_map_replace,
    compare_numbers,
    create_adder,
    extract_unique,
    filter_data,
    recursive_replace,
)


@dataclass
class UserIdentity:
    employee_id: Optional[str] = None
    name: Optional[str] = None


@dataclass
class ExecutionRun:
    started_at: str
    command: str
    status: str = "RUNNING"
    parameters: Dict[str, Any] = field(default_factory=dict)
    identity: UserIdentity = field(default_factory=UserIdentity)


def run_demo() -> None:
    """Print example results of every data processing function."""
    print("== compare_numbers ==")
    print(f"compare_numbers(1, 2)  -> {compare_numbers(1, 2)}")
    print(f"compare_numbers(5, 5)  -> {compare_numbers(5, 5)}")
    print(f"compare_numbers(3.5, 1) -> {compare_numbers(3.5, 1)}")

    print("== filter_data ==")
    print(f"filter_data([1,2,3,4], lambda x: x % 2 == 0) -> "
          f"{filter_data([1, 2, 3, 4], lambda x: x % 2 == 0)}")

    print("== create_adder ==")
    add5 = create_adder(5)
    print(f"create_adder(5)(10) -> {add5(10)}")

    print("== extract_unique ==")
    print(f"extract_unique([1,2,2,3,1,4]) -> {extract_unique([1, 2, 2, 3, 1, 4])}")

    print("== recursive_replace ==")
    template = {"a": [1, "x", {"b": "x"}], "c": "x"}
    print(f"recursive_replace(template, 'x', 'y') -> "
          f"{recursive_replace(template, 'x', 'y')}")

    print("== batch_map_replace ==")
    print(f"batch_map_replace(['red', 'blue'], {{'red': 'R', 'blue': 'B'}}) -> "
          f"{batch_map_replace(['red', 'blue'], {'red': 'R', 'blue': 'B'})}")


def run_tests() -> bool:
    """Run the unit tests with verbose output. Returns True if all passed."""
    suite = scoring.discover_tests()
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    return result.wasSuccessful()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description="Data processing and automated testing platform.",
    )
    parser.add_argument("--employee-id", default=None, help="employee ID of the submitter")
    parser.add_argument("--name", default=None, help="name of the submitter")
    parser.add_argument("--report", default=None,
                        help="path of a JSON file to archive the run and score report")
    subparsers = parser.add_subparsers(dest="command")
    subparsers.add_parser("all", help="run demo, tests and scoring (default)")
    subparsers.add_parser("demo", help="run example calls of all functions")
    subparsers.add_parser("test", help="run unit tests")
    subparsers.add_parser("score", help="run tests and print the score report")
    parser.set_defaults(command="all")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    command = args.command or "all"

    identity = UserIdentity(employee_id=args.employee_id, name=args.name)
    run = ExecutionRun(
        started_at=datetime.now().isoformat(timespec="seconds"),
        command=command,
        parameters={"report": args.report},
        identity=identity,
    )

    exit_code = 0
    tests_ok = True
    report = None

    if command in ("all", "demo"):
        run_demo()

    if command in ("all", "test", "score"):
        print(f"Submitter: {identity.name or '-'} ({identity.employee_id or '-'})")
        tests_ok = run_tests()
        if not tests_ok and command == "all":
            exit_code = 1

    if command in ("all", "score"):
        report = scoring.run_scoring()
        print()
        print(scoring.format_report(report))

    if command == "test" and not tests_ok:
        exit_code = 1

    run.status = "SUCCESS" if exit_code == 0 else "FAILED"

    if args.report:
        payload = {
            "execution_run": {
                "started_at": run.started_at,
                "command": run.command,
                "status": run.status,
                "parameters": run.parameters,
                "identity": asdict(run.identity),
            },
            "score_report": asdict(report) if report is not None else None,
        }
        scoring.write_json(payload, args.report)
        print(f"Report written to {args.report}")

    print(f"Execution status: {run.status}")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
