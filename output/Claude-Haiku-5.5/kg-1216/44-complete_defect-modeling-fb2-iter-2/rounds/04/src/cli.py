"""
Command-line interface for the Beijing Subway fare calculation system.

Supports interactive continuous queries in the form "Starting Station; Ending
Station", plus command-line options for output format, output file, query
mode, transfer limit, line preference and the data integrity check.
"""

from __future__ import annotations

import argparse
import sys
from typing import Callable, Optional

from data_loader import DATA_FILE_PATH
from data_manager import DataIntegrityChecker, DataManager
from fare_calculator import Sum_money  # noqa: F401  (re-exported for convenience)
from pathfinding import MODES, PathfindingConfig
from report import SUPPORTED_FORMATS, render_report
from route_planner import PlanningError, plan_route

PROMPT = "Enter query 'Starting Station; Ending Station' (or 'quit'): "
QUIT_COMMANDS = ("quit", "exit", "q")
FORMAT_ERROR = "Input format incorrect, please use 'Starting Station; Ending Station' format"


class CLIError(Exception):
    """User-facing error raised for invalid input."""


def build_parser() -> argparse.ArgumentParser:
    """Create the argument parser."""
    parser = argparse.ArgumentParser(description="Beijing Subway fare calculation system")
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file")
    parser.add_argument("--format", choices=SUPPORTED_FORMATS, default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=MODES, default="shortest_distance",
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser


def parse_station_pair(text: str) -> tuple[str, str]:
    """Split 'Starting Station; Ending Station' into its two parts."""
    parts = text.split(";")
    if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
        raise CLIError(FORMAT_ERROR)
    return parts[0].strip(), parts[1].strip()


def resolve_station(manager: DataManager, raw: str, label: str) -> str:
    """Standardize a station name or raise CLIError if it does not exist."""
    official = manager.standardize_station_name(raw)
    if official is None:
        raise CLIError(f"{label} station '{raw}' does not exist, please check the station name")
    return official


def handle_query(manager: DataManager, text: str, config: PathfindingConfig, fmt: str) -> str:
    """Process one query line and return the rendered report content."""
    start_raw, end_raw = parse_station_pair(text)
    start = resolve_station(manager, start_raw, "Starting")
    end = resolve_station(manager, end_raw, "Ending")
    if start == end:
        raise CLIError("Starting station cannot be the same as the ending station")
    route = plan_route(manager, start, end, config)
    return render_report(route, fmt).content


def append_to_file(path: str, content: str) -> None:
    """Append rendered output to a file."""
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(content + "\n\n")


def main(argv: Optional[list[str]] = None,
         input_func: Callable[[str], str] = input) -> int:
    """Run the CLI. Returns a process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        manager = DataManager(DATA_FILE_PATH)
    except (OSError, ValueError) as exc:
        print(f"Failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        checker = DataIntegrityChecker(manager)
        checker.run()
        print("\n".join(checker.report_lines()))
        return 0 if checker.last_check_passed else 1

    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be non-negative")

    preferred: list[str] = []
    if args.line_preference:
        canonical = manager.canonical_line_name(args.line_preference)
        if canonical is None:
            parser.error(f"unknown line '{args.line_preference}'")
        preferred = [canonical]

    config = PathfindingConfig(mode=args.mode, max_transfers=args.max_transfers,
                               preferred_lines=preferred)

    print("Beijing Subway Fare Calculator")
    print("Enter 'Starting Station; Ending Station' to query. Type 'quit' to exit.")
    while True:
        try:
            raw = input_func(PROMPT)
        except (EOFError, KeyboardInterrupt):
            print()
            break
        text = raw.strip()
        if not text:
            continue
        if text.lower() in QUIT_COMMANDS:
            break

        try:
            content = handle_query(manager, text, config, args.format)
        except (CLIError, PlanningError) as exc:
            print(f"Error: {exc}")
            continue
        except Exception as exc:  # last-resort guard so the session keeps running
            print(f"Unexpected error while processing query: {exc}")
            continue

        print(content)
        if args.output_file:
            try:
                append_to_file(args.output_file, content)
            except OSError as exc:
                print(f"Error: could not write output file: {exc}")
    return 0
