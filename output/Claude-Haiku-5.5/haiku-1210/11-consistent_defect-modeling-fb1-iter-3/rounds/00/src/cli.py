"""Command-line interface for the platform.

Usage (from the project root):
    python -m src [demo|test|score|all] [--employee-id ID] [--name NAME] [-v]
"""

import argparse
import datetime as _dt
import io
import json
import os
import re
import sys
from dataclasses import asdict
from typing import List, Optional

from src import utils
from src.scoring import RESULTS_DIR, ScoreReport, evaluate, format_report, run_suite

PLATFORM_NAME = "Localized Data Processing and Automated Testing Platform"
PLATFORM_VERSION = "1.0.0"
PLATFORM_DESCRIPTION = (
    "Command-line platform for common data processing operations "
    "with automated unit tests and local scoring."
)
COMMANDS = ("demo", "test", "score", "all")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description=f"{PLATFORM_NAME} v{PLATFORM_VERSION}. {PLATFORM_DESCRIPTION}",
    )
    parser.add_argument(
        "command",
        nargs="?",
        default="all",
        choices=COMMANDS,
        help="demo: run function demo; test: run unit tests; "
             "score: run tests and produce score report; all: demo + tests + score (default)",
    )
    parser.add_argument("--employee-id", dest="employee_id", default=None,
                        help="employee ID of the submitter")
    parser.add_argument("--name", dest="name", default=None,
                        help="name of the submitter")
    parser.add_argument("--results-dir", dest="results_dir", default=RESULTS_DIR,
                        help="directory where submission archives are written")
    parser.add_argument("-v", "--verbose", action="store_true",
                        help="verbose test output")
    parser.add_argument("--version", action="version",
                        version=f"{PLATFORM_NAME} {PLATFORM_VERSION}")
    return parser


def run_demo() -> None:
    """Print a short demonstration of every data processing function."""
    print("== Data processing demo ==")
    print("compare_numbers(3, 5)        =", utils.compare_numbers(3, 5))
    print("compare_numbers(5, 5)        =", utils.compare_numbers(5, 5))
    print("compare_numbers(7, 5)        =", utils.compare_numbers(7, 5))
    print("filter_data([1,2,3,4], even) =", utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))
    add10 = utils.create_adder(10)
    print("create_adder(10)(5)          =", add10(5))
    print("extract_unique([a,b,a,c,b])  =", utils.extract_unique(["a", "b", "a", "c", "b"]))
    print("recursive_replace(nested)    =", utils.recursive_replace(
        {"x": [1, {"y": 1}], "z": (1, 2)}, 1, 0))
    print("batch_map_replace(labels)    =", utils.batch_map_replace(
        ["red", "blue", "red"], {"red": "RED", "blue": "BLUE"}))
    print()


def _safe_tag(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]+", "_", text) or "anonymous"


def _archive_submission(args, argv: List[str], report: Optional[ScoreReport]) -> str:
    os.makedirs(args.results_dir, exist_ok=True)
    now = _dt.datetime.now()
    tag = _safe_tag(args.employee_id or args.name or "anonymous")
    path = os.path.join(args.results_dir, f"submission_{tag}_{now:%Y%m%d_%H%M%S}.json")
    record = {
        "userIdentity": {"employeeId": args.employee_id, "name": args.name},
        "submittedAt": now.isoformat(timespec="seconds"),
        "commandLineArgs": " ".join(argv),
        "command": args.command,
        "scoreReport": asdict(report) if report is not None else None,
    }
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(record, fh, indent=2, ensure_ascii=False)
    return path


def main(argv: Optional[List[str]] = None) -> int:
    raw_args = list(sys.argv[1:] if argv is None else argv)
    parser = build_parser()
    args = parser.parse_args(raw_args)

    if args.employee_id or args.name:
        print(f"Submitted by: {args.name or '-'} (employee ID: {args.employee_id or '-'})")
        print()

    if args.command == "demo":
        run_demo()
        return 0

    if args.command == "test":
        _, result = run_suite(sys.stdout, 2 if args.verbose else 1)
        return 0 if result.wasSuccessful() else 1

    if args.command == "score":
        report, _ = evaluate(io.StringIO(), 0)
        print(format_report(report))
        path = _archive_submission(args, raw_args, report)
        print(f"\nSubmission archived to: {path}")
        return 0

    # command == "all"
    run_demo()
    report, result = evaluate(sys.stdout, 2 if args.verbose else 1)
    print()
    print(format_report(report))
    path = _archive_submission(args, raw_args, report)
    print(f"\nSubmission archived to: {path}")
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main())
