"""Command-line interface for the platform."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from src.config import (
    DATA_PROCESSING_MODULES,
    DEFAULT_REPORT_DIR,
    PLATFORM_NAME,
    PLATFORM_VERSION,
)
from src.models import User
from src.scoring import format_report_text, run_scoring, run_unit_tests

COMMANDS = ("all", "test", "score", "info")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description=f"{PLATFORM_NAME} v{PLATFORM_VERSION}: run tests and local scoring.",
    )
    parser.add_argument(
        "command",
        nargs="?",
        default="all",
        choices=COMMANDS,
        help="all: run tests and scoring (default); test: unit tests only; "
        "score: scoring only; info: show platform information.",
    )
    parser.add_argument("--employee-id", default="anonymous", help="Employee ID of the submitter.")
    parser.add_argument("--name", default="anonymous", help="Name of the submitter.")
    parser.add_argument(
        "--report-dir",
        default=str(DEFAULT_REPORT_DIR),
        help="Directory where score reports are archived.",
    )
    parser.add_argument("--version", action="version", version=PLATFORM_VERSION)
    return parser


def _validate_identity(employee_id: str, name: str) -> None:
    if not employee_id.strip():
        raise ValueError("--employee-id must not be empty")
    if not name.strip():
        raise ValueError("--name must not be empty")


def _show_info() -> None:
    print(f"{PLATFORM_NAME} v{PLATFORM_VERSION}")
    print("Data processing functions:")
    for name in DATA_PROCESSING_MODULES:
        print(f"  - {name}")
    print("Commands: all, test, score, info")


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "info":
        _show_info()
        return 0

    try:
        _validate_identity(args.employee_id, args.name)
    except ValueError as exc:
        parser.error(str(exc))

    user = User(employee_id=args.employee_id.strip(), name=args.name.strip())
    report_dir = Path(args.report_dir)

    if args.command == "test":
        return 0 if run_unit_tests() else 1

    if args.command == "score":
        report, path = run_scoring(user, report_dir)
        print(format_report_text(report))
        print(f"Report archived at: {path}")
        return 0

    # command == "all"
    tests_ok = run_unit_tests()
    print()
    report, path = run_scoring(user, report_dir)
    print(format_report_text(report))
    print(f"Report archived at: {path}")
    print("All unit tests passed." if tests_ok else "Some unit tests failed.")
    return 0 if tests_ok else 1


if __name__ == "__main__":
    sys.exit(main())
