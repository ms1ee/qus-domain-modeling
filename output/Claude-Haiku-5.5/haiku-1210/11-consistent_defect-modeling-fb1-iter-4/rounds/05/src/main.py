"""Command-line entry point for the data processing and automated testing platform.

Usage examples:
    python src/main.py
    python src/main.py --employee-id E1001 --name "Alice"
    python src/main.py --no-demo --strict
    python src/main.py --version
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import List, Optional

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import utils  # noqa: E402
from scoring import (  # noqa: E402
    ROOT_DIR,
    TOTAL_POINTS,
    format_report,
    run_scoring,
    write_report,
)

PLATFORM_NAME = "DataProcessingTestPlatform"
PLATFORM_VERSION = "1.0.0"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="dataplatform",
        description="Run data processing demos, unit tests and local scoring in one command.",
    )
    parser.add_argument("--employee-id", default="anonymous",
                        help="Employee ID used to identify the submission (default: anonymous)")
    parser.add_argument("--name", default="anonymous",
                        help="Name of the submitter (default: anonymous)")
    parser.add_argument("--output-dir", default=None,
                        help="Directory for JSON score reports (default: <project>/reports)")
    parser.add_argument("--no-demo", action="store_true",
                        help="Skip the function demonstration")
    parser.add_argument("--no-report", action="store_true",
                        help="Do not write the JSON score report to disk")
    parser.add_argument("--strict", action="store_true",
                        help="Return exit code 1 unless the total score is full marks")
    parser.add_argument("--version", action="store_true",
                        help="Print platform name and version, then exit")
    return parser


def run_demo() -> None:
    """Print a short demonstration of every data processing function."""
    print("-- Function demonstration --")
    print("compare_numbers(3, 5)            =", utils.compare_numbers(3, 5))
    print("compare_numbers(5, 5)            =", utils.compare_numbers(5, 5))
    print("compare_numbers(7, 5)            =", utils.compare_numbers(7, 5))
    print("filter_data([1,2,3,4], even)     =",
          utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))
    add10 = utils.create_adder(10)
    print("create_adder(10)(5)              =", add10(5))
    print("extract_unique([1,2,2,3,1,4])    =", utils.extract_unique([1, 2, 2, 3, 1, 4]))
    print("recursive_replace(nested, 'x','y') =",
          utils.recursive_replace({"a": ["x", {"b": "x"}], "c": "z"}, "x", "y"))
    print("batch_map_replace(['cat','dog'], map) =",
          utils.batch_map_replace(["cat", "dog", "fish"], {"cat": "feline", "dog": "canine"}))
    print()


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.version:
        print(f"{PLATFORM_NAME} {PLATFORM_VERSION}")
        return 0

    employee_id = args.employee_id.strip() or "anonymous"
    name = args.name.strip() or "anonymous"

    print(f"{PLATFORM_NAME} {PLATFORM_VERSION}")
    print(f"Submitter: {name} ({employee_id})")
    print()

    if not args.no_demo:
        run_demo()

    print("-- Running unit tests and scoring --")
    report = run_scoring(employee_id=employee_id, name=name)
    print(format_report(report))

    if not args.no_report:
        output_dir = Path(args.output_dir) if args.output_dir else ROOT_DIR / "reports"
        path = write_report(report, output_dir)
        print(f"Report saved to: {path}")

    if args.strict and report.total_score < TOTAL_POINTS:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
