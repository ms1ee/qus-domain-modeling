"""Command-line interface: argument parsing, query validation and the query loop."""

import argparse
import json
import sys
from typing import Optional

from data_integrity import DataIntegrityChecker
from data_manager import DataManager
from fare_calculator import Sum_money
from pathfinding import (
    MODE_SHORTEST_DISTANCE,
    VALID_MODES,
    PathfindingConfig,
    find_route,
)
from report import PathReport, create_report

FORMAT_ERROR_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"
SAME_STATION_MESSAGE = "Starting station cannot be the same as the ending station"
PROMPT = "Enter query 'Starting Station; Ending Station' (type 'quit' to exit): "
EXIT_WORDS = ("quit", "exit", "q")


class QueryError(Exception):
    """A user-facing error raised while processing a query."""


def build_arg_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="subway_fare",
        description="Beijing Subway fare calculation system (interactive CLI).",
    )
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file")
    parser.add_argument("--format", choices=("text", "json"), default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=VALID_MODES, default=MODE_SHORTEST_DISTANCE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line name, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser


def parse_query_text(text: str) -> tuple[str, str]:
    """Split 'Starting Station; Ending Station' into two raw names.

    Raises:
        QueryError: If the input does not match the expected format.
    """
    if text.count(";") != 1:
        raise QueryError(FORMAT_ERROR_MESSAGE)
    start_raw, end_raw = (part.strip() for part in text.split(";"))
    if not start_raw or not end_raw:
        raise QueryError(FORMAT_ERROR_MESSAGE)
    return start_raw, end_raw


def resolve_query(data_manager: DataManager, text: str) -> tuple[str, str]:
    """Validate a query and return the standardized (start, end) station names.

    Raises:
        QueryError: On format, existence or logical validation errors.
    """
    start_raw, end_raw = parse_query_text(text)
    start = data_manager.resolve_station(start_raw)
    if start is None:
        raise QueryError(f"Starting station '{start_raw}' does not exist, please check the station name")
    end = data_manager.resolve_station(end_raw)
    if end is None:
        raise QueryError(f"Ending station '{end_raw}' does not exist, please check the station name")
    if start == end:
        raise QueryError(SAME_STATION_MESSAGE)
    return start, end


def compute_report(data_manager: DataManager, start: str, end: str,
                   config: PathfindingConfig, fmt: str) -> PathReport:
    """Compute the route and fare and build the report.

    Raises:
        QueryError: If path or fare calculation fails or no route exists.
    """
    try:
        route = find_route(data_manager.graph, start, end, config)
    except (KeyError, ValueError) as exc:
        raise QueryError(f"Path calculation failed: {exc}") from exc
    if route is None:
        raise QueryError(f"No route found from '{start}' to '{end}' under the current settings")

    try:
        fare = Sum_money(route.total_distance_meters)
    except (TypeError, ValueError) as exc:
        raise QueryError(f"Fare calculation failed: {exc}") from exc

    query_info = {
        "start_station": start,
        "end_station": end,
        "mode": config.mode,
        "max_transfers": config.max_transfers,
        "line_preference": config.preferred_lines[0] if config.preferred_lines else None,
    }
    return create_report(query_info, route, fare, fmt)


def _append_to_file(path: str, report: PathReport) -> None:
    """Append a report to the output file, separated from previous results."""
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(report.content)
        handle.write("\n\n")


def handle_query(data_manager: DataManager, text: str, config: PathfindingConfig,
                 fmt: str, output_file: Optional[str]) -> None:
    """Process one query line: validate, compute, print and optionally export.

    Raises:
        QueryError: For any user-facing error.
    """
    start, end = resolve_query(data_manager, text)
    report = compute_report(data_manager, start, end, config, fmt)
    print(report.content)
    if output_file:
        try:
            _append_to_file(output_file, report)
            print(f"Result appended to {output_file}")
        except OSError as exc:
            print(f"Warning: could not write output file: {exc}", file=sys.stderr)


def format_check_output(checker: DataIntegrityChecker) -> str:
    """Return the printable integrity check summary."""
    return checker.report()


def run_interactive(data_manager: DataManager, config: PathfindingConfig,
                    fmt: str, output_file: Optional[str]) -> int:
    """Run the continuous query loop until the user quits or input ends."""
    print("Beijing Subway Fare Calculation System")
    print("Enter a query as 'Starting Station; Ending Station'. Type 'quit' to exit.")
    while True:
        try:
            text = input(PROMPT)
        except (EOFError, KeyboardInterrupt):
            print()
            break
        stripped = text.strip()
        if not stripped:
            continue
        if stripped.lower() in EXIT_WORDS:
            break
        try:
            handle_query(data_manager, stripped, config, fmt, output_file)
        except QueryError as exc:
            print(f"Error: {exc}")
        except Exception as exc:  # last-resort guard so the session keeps running
            print(f"Unexpected error while processing the query: {exc}")
    print("Goodbye.")
    return 0


def main(argv=None) -> int:
    """Program entry point. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")

    data_manager = DataManager()
    try:
        data_manager.load()
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        checker = DataIntegrityChecker(data_manager)
        checker.check()
        print(format_check_output(checker))
        return 0 if checker.last_check_passed else 1

    preferred: list[str] = []
    if args.line_preference:
        line = data_manager.resolve_line(args.line_preference)
        if line is None:
            print(f"Error: line '{args.line_preference}' does not exist", file=sys.stderr)
            return 2
        preferred = [line]

    try:
        config = PathfindingConfig(args.mode, args.max_transfers, preferred)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    return run_interactive(data_manager, config, args.format, args.output_file)


if __name__ == "__main__":
    sys.exit(main())
