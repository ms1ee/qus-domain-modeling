"""Command-line interface for the data processing and testing platform."""
import argparse
import json
import os
import sys
from typing import List, Optional, TextIO

from . import utils
from .models import Execution, User
from .runner import run_all_tests
from .scoring import build_score_report, format_report_text, report_to_dict

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_TESTS_DIR = os.path.join(ROOT_DIR, "tests")
COMMAND_PREFIX = "python -m src"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=COMMAND_PREFIX,
        description="Run data processing demos and automated unit tests with local scoring.",
    )
    parser.add_argument("-e", "--employee-id", default=None, help="Employee ID of the submitter")
    parser.add_argument("-n", "--name", default=None, help="Name of the submitter")
    parser.add_argument(
        "--tests-dir",
        default=DEFAULT_TESTS_DIR,
        help="Directory containing test_*.py files (default: ./tests)",
    )
    parser.add_argument(
        "--json-output",
        default=None,
        help="Write the score report as JSON to this file path",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Print a demonstration of all data processing operations",
    )
    parser.add_argument(
        "--skip-tests",
        action="store_true",
        help="Skip running unit tests and scoring",
    )
    return parser


def _build_user(employee_id: Optional[str], name: Optional[str]) -> Optional[User]:
    if employee_id is None and name is None:
        return None
    return User(
        employeeId=(employee_id or "N/A").strip() or "N/A",
        name=(name or "N/A").strip() or "N/A",
    )


def _ensure_import_paths(tests_dir: str) -> None:
    for path in (ROOT_DIR, os.path.join(ROOT_DIR, "src"), tests_dir):
        if path not in sys.path:
            sys.path.insert(0, path)


def run_demo(out: TextIO) -> None:
    """Print examples of every data processing operation."""
    print("== Data Processing Demo ==", file=out)
    print(f"compare_numbers(3, 5) = {utils.compare_numbers(3, 5)}", file=out)
    print(f"compare_numbers(5, 5) = {utils.compare_numbers(5, 5)}", file=out)
    print(f"compare_numbers(7, 5) = {utils.compare_numbers(7, 5)}", file=out)
    evens = utils.filter_data([1, 2, 3, 4, 5, 6], lambda x: x % 2 == 0)
    print(f"filter_data(even) = {evens}", file=out)
    add10 = utils.create_adder(10)
    print(f"create_adder(10)(5) = {add10(5)}", file=out)
    print(f"extract_unique([3,1,3,2,1]) = {utils.extract_unique([3, 1, 3, 2, 1])}", file=out)
    nested = {"a": [1, {"b": 1}], "c": 2}
    print(
        f"recursive_replace({nested}, 1, 100) = "
        f"{utils.recursive_replace(nested, 1, 100)}",
        file=out,
    )
    print(
        f"batch_map_replace(['red','blue'], {{'red':'R','blue':'B'}}) = "
        f"{utils.batch_map_replace(['red', 'blue'], {'red': 'R', 'blue': 'B'})}",
        file=out,
    )


def main(argv: Optional[List[str]] = None) -> int:
    """Entry point. Returns 0 when all unit tests pass, otherwise 1."""
    raw_args = list(sys.argv[1:]) if argv is None else list(argv)
    parser = build_parser()
    args = parser.parse_args(raw_args)

    if args.employee_id is not None and not args.employee_id.strip():
        parser.error("--employee-id must not be empty")
    if args.name is not None and not args.name.strip():
        parser.error("--name must not be empty")

    user = _build_user(args.employee_id, args.name)
    command_line = " ".join([COMMAND_PREFIX] + raw_args)
    execution = Execution.create(command_line, user)

    print(f"Execution ID: {execution.executionId}")
    if user is not None:
        print(f"Submitted by: {user.name} ({user.employeeId})")
    else:
        print("Submitted by: not specified (use --employee-id and --name)")

    if args.demo:
        run_demo(sys.stdout)

    if args.skip_tests:
        return 0

    tests_dir = os.path.abspath(args.tests_dir)
    _ensure_import_paths(tests_dir)
    module_results = run_all_tests(tests_dir)
    if not module_results:
        print(f"Warning: no test_*.py files found in {tests_dir}", file=sys.stderr)

    report = build_score_report(module_results, execution)
    print(format_report_text(report))

    if args.json_output:
        with open(args.json_output, "w", encoding="utf-8") as fh:
            json.dump(report_to_dict(report), fh, indent=2)
        print(f"JSON report written to {args.json_output}")

    return 0 if module_results and report.overallPassRate == 1.0 else 1
