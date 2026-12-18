"""Command-line interface: argument parsing, input validation and the query loop."""
from __future__ import annotations

import argparse
import sys
from typing import List, Optional, Tuple

from data_manager import DataManager, StationNotFoundError
from fare_calculator import FareCalculationError
from integrity import run_integrity_check
from models import Query
from pathfinding import MODE_SHORTEST_DISTANCE, VALID_MODES, NoPathError, PathfindingConfig
from report import FORMAT_JSON, FORMAT_TEXT, render_report, write_report
from route_planner import plan_route

INPUT_FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"
EXIT_COMMANDS = ("q", "quit", "exit")


class InputFormatError(ValueError):
    """Raised when the query line does not follow 'Starting Station; Ending Station'."""


class QueryValidationError(ValueError):
    """Raised when a syntactically valid query is logically invalid."""


def build_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="subway_fare",
        description="Beijing Subway fare calculator: shortest path, transfers and fare.",
    )
    parser.add_argument("--output_file", default=None,
                        help="write the result of each query to this file (overwrites it)")
    parser.add_argument("--format", choices=[FORMAT_TEXT, FORMAT_JSON], default=FORMAT_TEXT,
                        help="output format: text (default) or json")
    parser.add_argument("--mode", choices=list(VALID_MODES), default=MODE_SHORTEST_DISTANCE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser


def parse_query_text(text: str) -> Tuple[str, str]:
    """Split 'Starting Station; Ending Station' into its two raw parts.

    Raises:
        InputFormatError: If the format is wrong.
    """
    parts = text.split(";")
    if len(parts) != 2:
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    return start, end


def _not_found_message(role: str, raw: str, manager: DataManager) -> str:
    message = f"{role} station '{raw}' does not exist, please check the station name"
    suggestions = manager.suggest(raw)
    if suggestions:
        message += f". Did you mean: {', '.join(suggestions)}?"
    return message


def validate_stations(manager: DataManager, start_raw: str, end_raw: str) -> Tuple[str, str]:
    """Standardise both station names and check existence and logical validity.

    Returns:
        Tuple of official (start, end) station names.

    Raises:
        StationNotFoundError: If a station does not exist.
        QueryValidationError: If start and end are the same station.
    """
    start = manager.standardize(start_raw)
    if start is None:
        raise StationNotFoundError(_not_found_message("Starting", start_raw, manager))
    end = manager.standardize(end_raw)
    if end is None:
        raise StationNotFoundError(_not_found_message("Ending", end_raw, manager))
    if start == end:
        raise QueryValidationError("Starting station cannot be the same as the ending station")
    return start, end


def _run_check(manager: DataManager) -> int:
    """Run the data integrity check, print the result and return an exit code."""
    graph = manager.graph
    result = run_integrity_check(manager)
    print("Data integrity check")
    print(f"Stations: {graph.node_count}, connections: {graph.edge_count}, "
          f"graph memory: {graph.memory_usage_mb():.3f} MB")
    if result.passed:
        print("Result: PASSED")
        return 0
    print("Result: FAILED")
    for issue in result.issues:
        print(f" - {issue}")
    return 1


def _handle_query(manager: DataManager, text: str, config: PathfindingConfig,
                  args: argparse.Namespace) -> None:
    """Process one query line end to end and print or export the result."""
    start_raw, end_raw = parse_query_text(text)
    start, end = validate_stations(manager, start_raw, end_raw)
    query = Query(
        start_station=start,
        end_station=end,
        mode=config.mode,
        max_transfers=config.max_transfers,
        line_preference=", ".join(config.preferred_lines) if config.preferred_lines else None,
    )
    route = plan_route(manager, start, end, config)
    report = render_report(route, query, args.format)
    if args.output_file:
        write_report(report, args.output_file)
        print(f"Result saved to {args.output_file}")
    else:
        print(report.content)


def _run_query_loop(manager: DataManager, args: argparse.Namespace,
                    line_preference: Optional[str]) -> int:
    """Interactive loop: read queries until the user quits."""
    config = PathfindingConfig(
        mode=args.mode,
        max_transfers=args.max_transfers,
        preferred_lines=[line_preference] if line_preference else [],
    )
    print("Beijing Subway fare calculator")
    print("Enter 'Starting Station; Ending Station' (or 'quit' to exit).")
    while True:
        try:
            text = input("> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        text = text.strip()
        if not text:
            continue
        if text.lower() in EXIT_COMMANDS:
            break
        try:
            _handle_query(manager, text, config, args)
        except (InputFormatError, StationNotFoundError, QueryValidationError, NoPathError) as exc:
            print(f"Error: {exc}")
        except FareCalculationError as exc:
            print(f"Fare calculation error: {exc}")
        except Exception as exc:  # keep the loop alive for unexpected failures
            print(f"Error: unexpected failure while processing the query: {exc}")
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point. Returns the process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")

    try:
        manager = DataManager()
    except (OSError, ValueError) as exc:
        print(f"Failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        return _run_check(manager)

    line_preference = None
    if args.line_preference:
        line_preference = manager.resolve_line(args.line_preference)
        if line_preference is None:
            available = ", ".join(manager.line_names())
            print(f"Error: unknown line preference '{args.line_preference}'. "
                  f"Available lines: {available}", file=sys.stderr)
            return 2
    return _run_query_loop(manager, args, line_preference)
