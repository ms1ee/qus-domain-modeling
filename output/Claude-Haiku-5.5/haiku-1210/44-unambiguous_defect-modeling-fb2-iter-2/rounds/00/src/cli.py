"""Command-line interface for the Beijing Subway fare calculator.

Run ``python src/main.py --help`` for the available options. In interactive
mode the user enters ``Starting Station; Ending Station`` queries repeatedly
until ``quit``.
"""

import argparse
import json
import re
import sys
from typing import Callable, Optional, Tuple

from data_manager import DataManager
from pathfinding import MODE_COMPREHENSIVE, VALID_MODES
from report import build_report, write_report_file
from trip_planner import PlanningError, Query, TripPlanner

INPUT_FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"
SEPARATOR_PATTERN = re.compile(r"[;；,，]")
QUIT_COMMANDS = ("quit", "exit", "q")
HELP_COMMANDS = ("help", "?")
STATION_COMMANDS = ("stations", "list")


class InputFormatError(Exception):
    """Raised when a query line does not follow the expected format."""


def parse_query_text(text: Optional[str]) -> Tuple[str, str]:
    """Split a query line into ``(start, end)`` station names.

    Accepts ``;``, ``,`` or their full-width equivalents as separators.

    Raises:
        InputFormatError: if the text does not contain exactly two non-empty parts.
    """
    if text is None:
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    parts = [part.strip() for part in SEPARATOR_PATTERN.split(text)]
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    return parts[0], parts[1]


def _non_negative_int(value: str) -> int:
    """argparse type for non-negative integers."""
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid integer value: '{value}'") from exc
    if number < 0:
        raise argparse.ArgumentTypeError("value must not be negative")
    return number


def build_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="subway_fare",
        description="Beijing Subway fare calculation system (shortest path + fare).",
    )
    parser.add_argument("--output_file", default=None,
                        help="write each query result to this file")
    parser.add_argument("--format", choices=["text", "json"], default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=list(VALID_MODES), default=MODE_COMPREHENSIVE,
                        help="path query mode (default: comprehensive)")
    parser.add_argument("--max_transfers", type=_non_negative_int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line name, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser


def run_query_session(args: argparse.Namespace, planner: TripPlanner,
                      data_manager: DataManager,
                      input_func: Callable[[str], str] = input,
                      output: Callable[..., None] = print) -> int:
    """Run the interactive query loop.

    Returns:
        Process exit code (0 on normal termination).
    """
    output("Beijing Subway fare calculator. Enter 'Starting Station; Ending Station'.")
    output("Commands: help, stations, quit")
    while True:
        try:
            text = input_func("Query> ")
        except (EOFError, KeyboardInterrupt):
            output("")
            break
        text = (text or "").strip()
        if not text:
            continue
        lowered = text.lower()
        if lowered in QUIT_COMMANDS:
            break
        if lowered in HELP_COMMANDS:
            output("Enter a query as 'Starting Station; Ending Station', e.g. 'Station A; Station B'.")
            continue
        if lowered in STATION_COMMANDS:
            output("Stations: " + ", ".join(data_manager.station_names()))
            continue

        try:
            start, end = parse_query_text(text)
            query = Query(
                start=start,
                end=end,
                mode=args.mode,
                max_transfers=args.max_transfers,
                line_preference=args.line_preference,
            )
            path = planner.plan(query)
            report = build_report(path, query, args.format, args.output_file)
            output(report.content)
            if args.output_file:
                written = write_report_file(report.content, args.output_file)
                output(f"Result written to {written}")
        except InputFormatError as exc:
            output(f"Error: {exc}")
        except PlanningError as exc:
            output(f"Error: {exc}")
        except ValueError as exc:
            output(f"Error: {exc}")
        except OSError as exc:
            output(f"Error: could not write output file: {exc}")
        except Exception as exc:  # last-resort guard keeps the session alive
            output(f"Error: unexpected failure while processing query: {exc}")
    return 0


def main(argv: Optional[list] = None) -> int:
    """Program entry point. Returns the process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        data_manager = DataManager()
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        print(f"Error: failed to load subway data: {exc}")
        return 1

    if args.check_data:
        ok, text = data_manager.check_integrity()
        print(text)
        return 0 if ok else 1

    if args.line_preference and args.line_preference.strip() not in data_manager.line_names():
        print(f"Error: Line '{args.line_preference}' does not exist")
        return 2

    planner = TripPlanner(data_manager)
    return run_query_session(args, planner, data_manager)


if __name__ == "__main__":
    sys.exit(main())
