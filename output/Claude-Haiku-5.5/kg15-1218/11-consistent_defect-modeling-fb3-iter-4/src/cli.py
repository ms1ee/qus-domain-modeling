"""Command-line interface.

Usage examples (run from the project root):
    python -m src
    python -m src --employee-id E001 --name "Alice" --output result.json
    python -m src --demo --format json
"""

import argparse
import json
import os
import sys
from datetime import datetime
from typing import List, Optional

from . import utils
from .scoring import DEFAULT_TESTS_DIR, ScoringScript


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description="Run data processing demos, unit tests and local scoring.",
    )
    parser.add_argument("--employee-id", default="", help="Employee ID of the submitter")
    parser.add_argument("--name", default="", help="Name of the submitter")
    parser.add_argument(
        "--tests-dir",
        default=DEFAULT_TESTS_DIR,
        help="Directory containing unit tests (default: tests/)",
    )
    parser.add_argument(
        "--output",
        default="",
        help="Path of a JSON file to archive the score report and submission info",
    )
    parser.add_argument(
        "--format",
        choices=["text", "json"],
        default="text",
        help="Console output format (default: text)",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Run a demonstration of every data processing operation first",
    )
    return parser


def run_demo() -> List[str]:
    """Execute every data operation on sample data and return printable lines."""
    lines = ["Demo of data processing operations:"]
    lines.append(f"compare_numbers(1, 2)      = {utils.compare_numbers(1, 2)}")
    lines.append(f"compare_numbers(5, 5)      = {utils.compare_numbers(5, 5)}")
    lines.append(f"compare_numbers(3.5, 1)    = {utils.compare_numbers(3.5, 1)}")

    values = [1, 5, 10, 15, 20]
    lines.append(
        f"filter_data({values}, x > 7) = {utils.filter_data(values, lambda x: x > 7)}"
    )

    add_ten = utils.create_adder(10)
    lines.append(f"create_adder(10)(5)        = {add_ten(5)}")

    seq = ["a", "b", "a", "c", "d", "c"]
    lines.append(f"extract_unique({seq}) = {utils.extract_unique(seq)}")

    config = {"host": "$HOST", "nested": ["$HOST", {"x": "$HOST"}]}
    lines.append(
        f"recursive_replace(config) = "
        f"{utils.recursive_replace(config, '$HOST', 'localhost')}"
    )

    labels = ["red", "green", "blue"]
    lines.append(
        f"batch_map_replace({labels}, mapping) = "
        f"{utils.batch_map_replace(labels, {'red': 'R', 'blue': 'B'})}"
    )
    return lines


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    raw_args = " ".join(argv if argv is not None else sys.argv[1:])
    submitted_at = datetime.now()

    if args.demo:
        for line in run_demo():
            print(line)
        print()

    script = ScoringScript(tests_dir=args.tests_dir)
    try:
        report = script.run(employee_id=args.employee_id, name=args.name)
    except FileNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.format == "json":
        print(json.dumps(report.to_dict(), indent=2, ensure_ascii=False))
    else:
        print(report.to_text())

    if args.output:
        archive = {
            "submission": {
                "submitted_at": submitted_at.isoformat(timespec="seconds"),
                "command_line_arguments": raw_args,
                "employee_id": args.employee_id,
                "name": args.name,
            },
            "report": report.to_dict(),
        }
        out_dir = os.path.dirname(os.path.abspath(args.output))
        os.makedirs(out_dir, exist_ok=True)
        with open(args.output, "w", encoding="utf-8") as fh:
            json.dump(archive, fh, indent=2, ensure_ascii=False)
        print(f"Report archived to {args.output}")

    return 0 if report.total_score == 100.0 else 1


if __name__ == "__main__":
    sys.exit(main())
