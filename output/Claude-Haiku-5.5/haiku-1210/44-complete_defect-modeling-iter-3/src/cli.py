"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import json
import sys
from typing import List, Optional, Tuple

from models import Query
from network import SubwayNetwork
from pathfinding import (
    MODE_SHORTEST_DISTANCE,
    VALID_MODES,
    NoPathError,
)
from report import FORMAT_TEXT, SUPPORTED_FORMATS, build_report, export_report
from route_planner import parse_preferred_lines, plan_route

INPUT_FORMAT_ERROR = "Input format incorrect, please use 'Starting Station; Ending Station' format"
EXIT_COMMANDS = ("exit", "quit", "q")
PROMPT = "Enter query ('Starting Station; Ending Station', or 'quit' to exit): "


class QueryInputError(ValueError):
    """Raised for invalid user input (format, unknown station, same station)."""


def build_arg_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="beijing_subway_fare",
        description="Beijing Subway fare calculation system (interactive CLI).",
    )
    parser.add_argument(
        "--output_file",
        default=None,
        help="Export the latest query result to this file.",
    )
    parser.add_argument(
        "--format",
        choices=SUPPORTED_FORMATS,
        default=FORMAT_TEXT,
        help="Output format: text or json (default: text).",
    )
    parser.add_argument(
        "--mode",
        choices=VALID_MODES,
        default=MODE_SHORTEST_DISTANCE,
        help="Path query mode (default: shortest_distance).",
    )
    parser.add_argument(
        "--max_transfers",
        type=int,
        default=None,
        help="Maximum number of allowed transfers.",
    )
    parser.add_argument(
        "--line_preference",
        default=None,
        help="Preferred line(s), e.g. 'Line 1' (comma-separated for several).",
    )
    parser.add_argument(
        "--check_data",
        action="store_true",
        help="Run the data integrity check and exit.",
    )
    return parser


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    """Parse command-line arguments."""
    return build_arg_parser().parse_args(argv)


def parse_query_text(text: str) -> Tuple[str, str]:
    """Split a 'Starting Station; Ending Station' input line.

    Raises:
        QueryInputError: If the input does not contain exactly two non-empty parts.
    """
    normalized = text.replace("\uff1b", ";")  # full-width semicolon
    parts = normalized.split(";")
    if len(parts) != 2:
        raise QueryInputError(INPUT_FORMAT_ERROR)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise QueryInputError(INPUT_FORMAT_ERROR)
    return start, end


def validate_stations(network: SubwayNetwork, start_raw: str, end_raw: str) -> Tuple[str, str]:
    """Standardize and validate the station names of a query.

    Returns:
        The official ``(start, end)`` station names.

    Raises:
        QueryInputError: On unknown stations or identical start and end.
    """
    start = network.resolve_station(start_raw)
    if start is None:
        raise QueryInputError(
            f"Starting station '{start_raw}' does not exist, please check the station name"
        )
    end = network.resolve_station(end_raw)
    if end is None:
        raise QueryInputError(
            f"Ending station '{end_raw}' does not exist, please check the station name"
        )
    if start == end:
        raise QueryInputError("Starting station cannot be the same as the ending station")
    return start, end


def run_data_check(network: SubwayNetwork) -> int:
    """Print the integrity report. Returns 0 when there are no errors, else 1."""
    report = network.check_integrity()
    print("Data integrity check")
    print("-" * 40)
    print(f"Stations    : {len(network.station_names())}")
    print(f"Connections : {network.graph.edge_count}")
    print(f"Lines       : {len(network.lines())}")
    print()
    if report.errors:
        print(f"Errors ({len(report.errors)}):")
        for message in report.errors:
            print(f"  [ERROR] {message}")
    else:
        print("Errors: none")
    if report.warnings:
        print(f"Warnings ({len(report.warnings)}):")
        for message in report.warnings:
            print(f"  [WARN]  {message}")
    else:
        print("Warnings: none")
    print()
    print("Result: " + ("PASSED" if report.ok else "FAILED"))
    return 0 if report.ok else 1


def execute_query(network: SubwayNetwork, text: str, args: argparse.Namespace) -> str:
    """Process one query line and return the rendered report content.

    Raises:
        QueryInputError: For invalid input.
        NoPathError: If no route exists under the constraints.
    """
    start_raw, end_raw = parse_query_text(text)
    start, end = validate_stations(network, start_raw, end_raw)
    query = Query(
        start_station=start,
        end_station=end,
        mode=args.mode,
        max_transfers=args.max_transfers,
        line_preference=args.line_preference,
    )
    try:
        route = plan_route(network, query)
    except NoPathError:
        raise
    except Exception as exc:  # fare or other calculation failure
        raise RuntimeError(f"Route or fare calculation failed: {exc}") from exc
    report = build_report(query, route, args.format)
    if args.output_file:
        export_report(report, args.output_file)
    return report.content


def run_interactive(network: SubwayNetwork, args: argparse.Namespace) -> int:
    """Run the continuous query loop until the user exits."""
    print("Beijing Subway Fare Calculator")
    print("Enter 'Starting Station; Ending Station' (for example: Station A; Station B).")
    while True:
        try:
            raw = input(PROMPT)
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_COMMANDS:
            return 0

        try:
            content = execute_query(network, text, args)
        except QueryInputError as exc:
            print(f"Error: {exc}")
            continue
        except NoPathError as exc:
            print(f"Path calculation error: {exc}")
            continue
        except RuntimeError as exc:
            print(f"Calculation error: {exc}")
            continue
        except Exception as exc:  # unexpected failures must not end the session
            print(f"Unexpected error: {exc}")
            continue

        print()
        print(content)
        print()
        if args.output_file:
            print(f"Result exported to: {args.output_file}")
            print()


def main(argv: Optional[List[str]] = None) -> int:
    """Entry point. Returns the process exit code."""
    args = parse_args(argv)

    if args.max_transfers is not None and args.max_transfers < 0:
        print("Error: --max_transfers must be a non-negative integer", file=sys.stderr)
        return 2

    try:
        network = SubwayNetwork.from_file()
    except (OSError, json.JSONDecodeError, ValueError, KeyError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    for warning in network.load_warnings:
        print(f"Warning: {warning}", file=sys.stderr)

    if args.check_data:
        return run_data_check(network)

    if args.line_preference:
        preferred = parse_preferred_lines(args.line_preference)
        known = set(network.lines())
        unknown = [line for line in preferred if line not in known]
        if unknown:
            print(
                f"Warning: unknown line(s) in --line_preference: {', '.join(unknown)}",
                file=sys.stderr,
            )

    return run_interactive(network, args)
