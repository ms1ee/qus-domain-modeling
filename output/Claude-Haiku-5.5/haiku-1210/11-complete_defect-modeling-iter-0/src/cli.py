"""Command-line interface: one command runs the demo, the tests and the scoring."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Optional

from .scoring import (
    DEFAULT_TESTS_DIR,
    PROJECT_ROOT,
    Submission,
    build_report,
    format_report,
    report_to_dict,
    save_report_json,
)
from .utils import (
    batch_map_replace,
    compare_numbers,
    create_adder,
    extract_unique,
    filter_data,
    recursive_replace,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description="Run data processing demo, unit tests and local scoring.",
    )
    parser.add_argument(
        "-e", "--employee-id", default="UNKNOWN",
        help="employee ID used to identify the submission (default: UNKNOWN)",
    )
    parser.add_argument(
        "-n", "--name", dest="user_name", default="UNKNOWN",
        help="user name used to identify the submission (default: UNKNOWN)",
    )
    parser.add_argument(
        "--tests-dir", type=Path, default=DEFAULT_TESTS_DIR,
        help="directory containing test_*.py files (default: <project>/tests)",
    )
    parser.add_argument(
        "-o", "--output", type=Path, default=None,
        help="optional path to write the JSON score report",
    )
    parser.add_argument(
        "--json", action="store_true",
        help="print the score report as JSON instead of text",
    )
    parser.add_argument(
        "--demo", action="store_true",
        help="print examples of every data processing operation",
    )
    return parser


def run_demo() -> list[str]:
    """Execute every processing operation on sample data and return printable lines."""
    lines = ["Data processing demo", "-" * 60]
    lines.append(f"compare_numbers(3, 7) = {compare_numbers(3, 7)}")
    lines.append(f"compare_numbers(7, 7) = {compare_numbers(7, 7)}")
    lines.append(f"compare_numbers(9, 7) = {compare_numbers(9, 7)}")

    lines.append(f"filter_data([1, 2, 3, 4, 5], even) = {filter_data([1, 2, 3, 4, 5], lambda x: x % 2 == 0)}")

    add_ten = create_adder(10)
    lines.append(f"create_adder(10)(5) = {add_ten(5)}")

    lines.append(f"extract_unique(['a', 'b', 'a', 'c', 'b']) = {extract_unique(['a', 'b', 'a', 'c', 'b'])}")

    template = {"name": "{user}", "tags": ["{user}", "static"], "nested": {"owner": "{user}"}}
    lines.append(
        "recursive_replace(template, '{user}', 'alice') = "
        f"{recursive_replace(template, '{user}', 'alice')}"
    )

    lines.append(
        "batch_map_replace(['red', 'blue', 'green'], {'red': 'R', 'blue': 'B'}) = "
        f"{batch_map_replace(['red', 'blue', 'green'], {'red': 'R', 'blue': 'B'})}"
    )
    return lines


def main(argv: Optional[list[str]] = None) -> int:
    """Entry point. Returns 0 when every unit test passes, 1 otherwise."""
    parser = build_parser()
    args = parser.parse_args(argv)

    employee_id = args.employee_id.strip() or "UNKNOWN"
    user_name = args.user_name.strip() or "UNKNOWN"
    submission = Submission(employee_id=employee_id, user_name=user_name)

    if args.demo:
        print("\n".join(run_demo()))
        print()

    report = build_report(
        submission=submission,
        tests_dir=args.tests_dir,
        project_root=PROJECT_ROOT,
    )

    if args.json:
        print(json.dumps(report_to_dict(report), indent=2, ensure_ascii=False))
    else:
        print(format_report(report))

    if args.output is not None:
        path = save_report_json(report, args.output)
        print(f"JSON report written to {path}", file=sys.stderr)

    all_passed = bool(report.test_results) and all(t.passed for t in report.test_results)
    return 0 if all_passed else 1
