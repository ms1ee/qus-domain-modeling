"""Command-line interface: argument parsing, input validation, interactive loop."""

import argparse
import re
import sys

from data_loader import DATA_FILE_PATH, DataLoadError
from data_manager import DataManager
from models import Query
from pathfinding import (
    MODE_COMPREHENSIVE,
    VALID_MODES,
    PathfindingConfig,
    PathfindingError,
    find_route,
)
from reporting import build_summary, format_json, format_text

# Accepted separators between starting and ending station (semicolon or comma).
SEPARATOR_PATTERN = re.compile(r"\s*[;,；，]\s*")
EXIT_COMMANDS = ("q", "quit", "exit")
QUERY_PROMPT = "Enter query ('Starting Station; Ending Station', or 'q' to quit): "


class InputFormatError(Exception):
    """Raised when the user input does not follow the expected format."""


class QueryError(Exception):
    """Raised for logical or lookup errors in a query."""


def parse_query_input(text):
    """Split 'Starting Station; Ending Station' into two station names.

    Raises:
        InputFormatError: if the input does not contain exactly two non-empty parts.
    """
    parts = [p.strip() for p in SEPARATOR_PATTERN.split(text.strip())]
    if len(parts) != 2 or not all(parts):
        raise InputFormatError(
            "Input format incorrect, please use 'Starting Station; Ending Station' format"
        )
    return parts[0], parts[1]


def _non_negative_int(value):
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid integer: {value!r}") from exc
    if number < 0:
        raise argparse.ArgumentTypeError("value must be non-negative")
    return number


def build_arg_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (Dijkstra-based route planning)."
    )
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file")
    parser.add_argument("--format", choices=("text", "json"), default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=VALID_MODES, default=MODE_COMPREHENSIVE,
                        help="path query mode (default: comprehensive)")
    parser.add_argument("--max_transfers", type=_non_negative_int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line name(s), comma separated, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run data integrity check and exit")
    return parser


def _resolve_station(network, raw_name, role, notices):
    """Standardize a station name; record a notice if it was matched approximately."""
    resolved = network.resolve_station(raw_name)
    if resolved is None:
        raise QueryError(
            f"{role} station '{raw_name}' does not exist, please check the station name"
        )
    if resolved != raw_name.strip():
        notices.append(f"Note: {role.lower()} station '{raw_name.strip()}' matched to '{resolved}'")
    return resolved


def handle_query(manager, config, raw_input, output_format):
    """Process one query string.

    Returns:
        str: the rendered report (preceded by any matching notices).

    Raises:
        InputFormatError, QueryError: for user-facing validation problems.
    """
    origin_raw, destination_raw = parse_query_input(raw_input)
    network = manager.network
    notices = []
    origin = _resolve_station(network, origin_raw, "Starting", notices)
    destination = _resolve_station(network, destination_raw, "Ending", notices)
    if origin == destination:
        raise QueryError("Starting station cannot be the same as the ending station")

    try:
        route = find_route(network, origin, destination, config)
    except PathfindingError as exc:
        raise QueryError(f"Path calculation failed: {exc}") from exc
    if route is None:
        raise QueryError(f"No route found from '{origin}' to '{destination}' under current constraints")
    if config.max_transfers is not None and route.transfer_count > config.max_transfers:
        raise QueryError(
            f"No route found within {config.max_transfers} transfer(s); "
            f"best route needs {route.transfer_count}"
        )

    try:
        summary = build_summary(route)
    except ValueError as exc:
        raise QueryError(f"Fare calculation failed: {exc}") from exc

    query = Query(
        origin_station=origin,
        destination_station=destination,
        mode=config.mode,
        max_transfers=config.max_transfers,
        line_preference=", ".join(config.preferred_lines) if config.preferred_lines else None,
    )
    if output_format == "json":
        body = format_json(query, route, summary)
    else:
        body = format_text(query, route, summary)
    return "\n".join(notices + [body]) if notices else body


def export_report(path, content):
    """Append report content to an output file."""
    try:
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(content + "\n\n")
    except OSError as exc:
        print(f"Could not write output file '{path}': {exc}")


def run_interactive(manager, config, output_format, output_file=None, input_func=input):
    """Run the continuous query loop until the user quits or input ends."""
    print("Beijing Subway Fare Calculation System")
    print("Enter 'Starting Station; Ending Station' to query. Type 'q' to quit.")
    while True:
        try:
            raw = input_func(QUERY_PROMPT)
        except (EOFError, KeyboardInterrupt):
            print()
            break
        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_COMMANDS:
            break

        try:
            report = handle_query(manager, config, text, output_format)
        except InputFormatError as exc:
            print(f"Error: {exc}")
            continue
        except QueryError as exc:
            print(f"Error: {exc}")
            continue
        except Exception as exc:  # defensive: keep the session alive
            print(f"Unexpected error during calculation: {exc}")
            continue

        print(report)
        if output_file:
            export_report(output_file, report)
    print("Goodbye.")


def main(argv=None, input_func=input):
    """CLI entry point. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        manager = DataManager(DATA_FILE_PATH)
    except DataLoadError as exc:
        print(f"Failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        report = manager.check_integrity()
        text = report.format()
        print(text)
        if args.output_file:
            export_report(args.output_file, text)
        return 0 if report.is_ok else 1

    preferred = []
    if args.line_preference:
        preferred = [item.strip() for item in args.line_preference.split(",") if item.strip()]
        known_lines = set(manager.network.all_lines())
        for line in preferred:
            if line not in known_lines:
                print(f"Warning: line preference '{line}' is not a known line")

    try:
        config = PathfindingConfig(
            mode=args.mode,
            max_transfers=args.max_transfers,
            preferred_lines=preferred,
        )
    except ValueError as exc:
        print(f"Invalid configuration: {exc}", file=sys.stderr)
        return 2

    run_interactive(manager, config, args.format, args.output_file, input_func)
    return 0
