"""Command-line interface for the localized data processing platform.

Usage examples (from the project root):

    python -m src                                  # run demo, tests and scoring
    python -m src all --employee-id E1001 --name "Alice"
    python -m src demo
    python -m src test --tests-dir tests
    python -m src score --json --output-dir reports
"""

import argparse
import datetime as _dt
import json
import sys
import unittest
import uuid
from pathlib import Path
from typing import Optional, Sequence

from . import utils
from .scoring import (
    DEFAULT_TESTS_DIR,
    PROJECT_ROOT,
    discover_suite,
    format_report,
    generate_report,
)

DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "reports"
COMMANDS = ("all", "demo", "test", "score")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description="Run data processing demos, unit tests and local scoring.",
    )
    parser.add_argument(
        "command",
        nargs="?",
        default="all",
        choices=COMMANDS,
        help="all (default): demo + tests + score; demo; test; score",
    )
    parser.add_argument("--employee-id", default="UNKNOWN", help="Employee ID of the submitter")
    parser.add_argument("--name", default="Anonymous", help="Name of the submitter")
    parser.add_argument(
        "--output-dir",
        default=str(DEFAULT_OUTPUT_DIR),
        help="Directory where execution records are archived as JSON",
    )
    parser.add_argument(
        "--tests-dir",
        default=str(DEFAULT_TESTS_DIR),
        help="Directory containing test_*.py files",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print the score report as JSON instead of a table",
    )
    return parser


def run_demo() -> dict:
    """Exercise every utility function once and print the results."""
    results = {
        "compare_numbers(3, 5)": utils.compare_numbers(3, 5),
        "filter_data(range(6), even)": utils.filter_data(range(6), lambda x: x % 2 == 0),
        "create_adder(10)(5)": utils.create_adder(10)(5),
        "extract_unique(['a','b','a','c'])": utils.extract_unique(["a", "b", "a", "c"]),
        "recursive_replace({'x': [1, 2, {'y': 2}]}, 2, 20)": utils.recursive_replace(
            {"x": [1, 2, {"y": 2}]}, 2, 20
        ),
        "batch_map_replace(['red', 'blue'], {'red': 'RED'})": utils.batch_map_replace(
            ["red", "blue"], {"red": "RED"}
        ),
    }
    print("Demo of data processing operations:")
    for expression, value in results.items():
        print(f"  {expression} -> {value!r}")
    return results


def run_unit_tests(tests_dir: Path) -> bool:
    """Run the unit tests verbosely. Returns True if all tests passed."""
    suite = discover_suite(tests_dir)
    if suite.countTestCases() == 0:
        print(f"No tests found in: {tests_dir}")
        return False
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return result.wasSuccessful()


def save_execution_record(output_dir: Path, record: dict) -> Path:
    """Archive an execution record as JSON and return its path."""
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / f"execution_{record['executionId']}.json"
    with path.open("w", encoding="utf-8") as handle:
        json.dump(record, handle, indent=2, ensure_ascii=False, default=str)
    return path


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    execution_id = str(uuid.uuid4())
    timestamp = _dt.datetime.now().isoformat(timespec="seconds")
    tests_dir = Path(args.tests_dir)
    output_dir = Path(args.output_dir)

    exit_code = 0
    demo_results = None
    tests_passed = None
    score_report = None

    if args.command in ("all", "demo"):
        demo_results = run_demo()

    if args.command in ("all", "test"):
        tests_passed = run_unit_tests(tests_dir)
        if not tests_passed:
            exit_code = 1

    if args.command in ("all", "score"):
        score_report = generate_report(tests_dir)
        if args.json:
            print(json.dumps(score_report.to_dict(), indent=2, ensure_ascii=False))
        else:
            print(format_report(score_report))

    record = {
        "executionId": execution_id,
        "timestamp": timestamp,
        "user": {"employeeId": args.employee_id, "name": args.name},
        "parameters": {
            "command": args.command,
            "testsDir": str(tests_dir),
            "outputDir": str(output_dir),
            "json": args.json,
        },
        "demoResults": demo_results,
        "testsPassed": tests_passed,
        "scoreReport": score_report.to_dict() if score_report else None,
        "exitCode": exit_code,
    }
    path = save_execution_record(output_dir, record)
    print(f"Execution {execution_id} archived to: {path}")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
