"""Command-line interface for the data processing platform.

Usage:
    python -m src demo  [--employee-id ID] [--name NAME]
    python -m src test  [--employee-id ID] [--name NAME]
    python -m src score [--employee-id ID] [--name NAME] [--output PATH]
    python -m src run   [--employee-id ID] [--name NAME] [--output PATH]
"""

import argparse
import json
import sys
import unittest
from datetime import datetime
from typing import List, Optional

from . import PLATFORM_NAME, PLATFORM_VERSION
from . import scoring
from . import utils

SUPPORTED_COMMANDS = ("demo", "test", "score", "run")
LOG_FILE = scoring.REPORTS_DIR / "command_log.jsonl"


def cmd_demo() -> int:
    """Show example usage of every data processing function."""
    print("== Data processing demo ==")
    print("compare_numbers(3, 5)            ->", utils.compare_numbers(3, 5))
    print("compare_numbers(5, 5)            ->", utils.compare_numbers(5, 5))
    print("compare_numbers(7, 5)            ->", utils.compare_numbers(7, 5))
    print("filter_data([1,2,3,4], even)     ->",
          utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))
    add_ten = utils.create_adder(10)
    print("create_adder(10)(5)              ->", add_ten(5))
    print("extract_unique([1,2,2,3,1,4])    ->",
          utils.extract_unique([1, 2, 2, 3, 1, 4]))
    print("recursive_replace({'a':[1,'x']}, 'x', 'y') ->",
          utils.recursive_replace({"a": [1, "x"]}, "x", "y"))
    print("batch_map_replace(['cat','dog'], {'cat':'kitten'}) ->",
          utils.batch_map_replace(["cat", "dog"], {"cat": "kitten"}))
    return 0


def cmd_test() -> int:
    """Run all unit tests in the tests/ directory with verbose output."""
    tests_dir = scoring.TESTS_DIR
    if not tests_dir.is_dir():
        print(f"Tests directory not found: {tests_dir}", file=sys.stderr)
        return 1
    scoring.ensure_import_path()
    suite = unittest.TestLoader().discover(
        start_dir=str(tests_dir),
        pattern="test_*.py",
        top_level_dir=str(tests_dir),
    )
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


def cmd_score(employee_id: str, name: str, output: Optional[str]) -> int:
    """Run tests, compute module scores and archive the report."""
    report = scoring.generate_score_report(employee_id, name)
    print(scoring.format_report(report))
    path = scoring.default_report_path(employee_id) if output is None else output
    saved = scoring.save_report(report, path)
    print(f"Report saved to: {saved}")
    return 0


def cmd_run(employee_id: str, name: str, output: Optional[str]) -> int:
    """Execute the demo and then the scoring workflow."""
    code = cmd_demo()
    print()
    score_code = cmd_score(employee_id, name, output)
    return code or score_code


def log_command(command: str, parameters: str) -> None:
    """Append a CommandExecution record to the command log (best effort)."""
    record = {
        "command": command,
        "parameters": parameters,
        "executedAt": datetime.now().isoformat(timespec="seconds"),
    }
    try:
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        with LOG_FILE.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    except OSError as exc:
        print(f"Warning: could not write command log: {exc}", file=sys.stderr)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description=f"{PLATFORM_NAME} command-line interface.",
    )
    parser.add_argument(
        "--version", action="version", version=f"{PLATFORM_NAME} {PLATFORM_VERSION}"
    )

    identity = argparse.ArgumentParser(add_help=False)
    identity.add_argument("--employee-id", default="anonymous",
                          help="Employee ID used to identify the submission.")
    identity.add_argument("--name", default="anonymous",
                          help="Name of the submitter.")

    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("demo", parents=[identity],
                          help="Show examples of all data processing functions.")
    subparsers.add_parser("test", parents=[identity],
                          help="Run all unit tests.")

    score_parser = subparsers.add_parser("score", parents=[identity],
                                         help="Run tests and produce a score report.")
    score_parser.add_argument("--output", default=None,
                              help="Path of the JSON report file to write.")

    run_parser = subparsers.add_parser("run", parents=[identity],
                                       help="Run demo and scoring in one step.")
    run_parser.add_argument("--output", default=None,
                            help="Path of the JSON report file to write.")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    params = {k: v for k, v in vars(args).items() if k != "command"}
    params_str = " ".join(f"{k}={v}" for k, v in params.items())
    log_command(args.command, params_str)

    if args.command == "demo":
        return cmd_demo()
    if args.command == "test":
        return cmd_test()
    if args.command == "score":
        return cmd_score(args.employee_id, args.name, args.output)
    if args.command == "run":
        return cmd_run(args.employee_id, args.name, args.output)

    parser.error(f"Unsupported command: {args.command}")
    return 2


if __name__ == "__main__":
    sys.exit(main())
