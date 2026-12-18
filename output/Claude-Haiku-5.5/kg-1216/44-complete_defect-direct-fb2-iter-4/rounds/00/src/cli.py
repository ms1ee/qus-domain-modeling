"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import json
import sys

from errors import (
    DataError,
    FareCalculationError,
    InputFormatError,
    PathNotFoundError,
    QueryLogicError,
    StationNotFoundError,
    SubwayError,
)
from fare_calculator import format_fare  # noqa: F401  (re-exported for convenience)
from network import SubwayNetwork
from pathfinding import MODE_SHORTEST_DISTANCE, VALID_MODES, PathfindingConfig, query_route
from visualization import build_record, export_records, format_json, format_text

INPUT_FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"
EXIT_WORDS = ("quit", "exit")


def build_arg_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="beijing_subway_fare",
        description="Beijing Subway fare calculator with shortest-path routing.",
    )
    parser.add_argument("--output_file", default=None,
                        help="export query results to this file")
    parser.add_argument("--format", choices=("text", "json"), default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=VALID_MODES, default=MODE_SHORTEST_DISTANCE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help='preferred line, e.g. "Line 1"')
    parser.add_argument("--check_data", action="store_true",
                        help="run data integrity check and exit")
    return parser


def parse_query(text):
    """Split a 'Starting Station; Ending Station' query into two raw names.

    Raises:
        InputFormatError: if the separator count or emptiness is wrong.
    """
    parts = text.split(";")
    if len(parts) != 2:
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    return start, end


def standardize_stations(network, start_raw, end_raw):
    """Map raw names to official names and validate the logical constraints.

    Raises:
        StationNotFoundError: if either station is unknown.
        QueryLogicError: if start and end are the same station.
    """
    start = network.standardize_name(start_raw)
    if start is None:
        raise StationNotFoundError(start_raw, "Starting")
    end = network.standardize_name(end_raw)
    if end is None:
        raise StationNotFoundError(end_raw, "Ending")
    if start == end:
        raise QueryLogicError("Starting station cannot be the same as the ending station")
    return start, end


def process_query(network, text, config):
    """Run one complete query and return its record."""
    start_raw, end_raw = parse_query(text)
    start, end = standardize_stations(network, start_raw, end_raw)
    route = query_route(network, start, end, config)
    query_info = {
        "start": start,
        "end": end,
        "mode": config.mode,
        "max_transfers": config.max_transfers,
        "line_preference": ", ".join(config.preferred_lines) if config.preferred_lines else None,
    }
    return build_record(query_info, route)


def render_record(record, fmt):
    """Render one record for console output."""
    if fmt == "json":
        return format_json(record)
    return format_text(record)


def run_interactive(network, config, output_file=None, fmt="text"):
    """Run the continuous query loop until the user quits or input ends."""
    records = []
    print("Beijing Subway Fare Calculator")
    print("Enter a query as 'Starting Station; Ending Station' (type 'quit' to exit).")
    while True:
        try:
            text = input("> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        text = text.strip()
        if not text:
            continue
        if text.lower() in EXIT_WORDS:
            break
        try:
            record = process_query(network, text, config)
        except PathNotFoundError as exc:
            print(f"Path error: {exc}")
            continue
        except SubwayError as exc:
            print(f"Error: {exc}")
            continue
        except Exception as exc:  # defensive: keep the session alive
            print(f"Unexpected error while processing the query: {exc}")
            continue

        print(render_record(record, fmt))
        records.append(record)
        if output_file:
            try:
                export_records(records, output_file, fmt)
            except OSError as exc:
                print(f"Error: could not write output file: {exc}")
    return 0


def main(argv=None):
    """Entry point of the CLI. Returns a process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        network = SubwayNetwork()
    except DataError as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        issues = network.check_integrity()
        if issues:
            print("Data integrity check FAILED:")
            for issue in issues:
                print(f"  - {issue}")
            return 1
        print("Data integrity check passed.")
        return 0

    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")

    preferred = []
    if args.line_preference:
        pref = args.line_preference.strip()
        if pref not in network.line_names():
            print(f"Warning: line '{pref}' is not in the network; line preference has no effect.",
                  file=sys.stderr)
        preferred = [pref]

    try:
        config = PathfindingConfig(
            mode=args.mode,
            max_transfers=args.max_transfers,
            preferred_lines=preferred,
        )
    except ValueError as exc:
        parser.error(str(exc))
        return 2

    return run_interactive(network, config, args.output_file, args.format)


__all__ = ["main", "parse_query", "standardize_stations", "process_query", "run_interactive"]

_unused = (json, FareCalculationError)
