"""Command-line interface for the Beijing Subway fare calculator."""

import argparse
import re

from data_loader import DataLoadError
from fare_calculator import FareCalculationError
from network import NetworkError, StationNotFoundError, SubwayNetwork
from pathfinding import (
    DEFAULT_MODE,
    PathfindingConfig,
    PathfindingError,
    PathNotFoundError,
    VALID_MODES,
    find_route,
)
from reporting import REPORT_FORMATS, build_route_summary, export_results, render_result


# Accepts ';' as the documented separator, and comma variants for convenience.
QUERY_SEPARATOR_PATTERN = re.compile(r"[;,\uff0c\uff1b]")
EXIT_COMMANDS = ("q", "quit", "exit")


class QueryError(Exception):
    """Base error for a user query that cannot be answered."""


class QueryFormatError(QueryError):
    """Raised when the query text does not follow the expected format."""


def _non_negative_int(value):
    """argparse type: parse a non-negative integer."""
    try:
        parsed = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid integer value: '{value}'") from exc
    if parsed < 0:
        raise argparse.ArgumentTypeError("value must not be negative")
    return parsed


def build_arg_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="subway_fare",
        description="Beijing Subway fare calculation and route query system.",
    )
    parser.add_argument("--output_file", default=None,
                        help="export query results to this file")
    parser.add_argument("--format", choices=REPORT_FORMATS, default="text",
                        help="output format: text or json (default: text)")
    parser.add_argument("--mode", choices=VALID_MODES, default=DEFAULT_MODE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=_non_negative_int, default=None,
                        help="maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line name, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run data integrity checks and exit")
    return parser


def parse_query(text):
    """Split 'Starting Station; Ending Station' into its two parts.

    Raises:
        QueryFormatError: If the text does not contain exactly two non-empty parts.
    """
    parts = QUERY_SEPARATOR_PATTERN.split(text.strip())
    if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
        raise QueryFormatError(
            "Input format incorrect, please use 'Starting Station; Ending Station' format"
        )
    return parts[0].strip(), parts[1].strip()


def resolve_query(network, text):
    """Parse a query and standardize both station names.

    Returns:
        tuple: ``(start_name, end_name, notices)`` where ``notices`` lists
        messages about names that were matched to a nearest station.

    Raises:
        QueryError: For format, existence or logical errors.
    """
    start_raw, end_raw = parse_query(text)
    notices = []
    resolved = []
    for label, raw in (("Starting", start_raw), ("Ending", end_raw)):
        try:
            official, exact = network.resolve_station(raw)
        except StationNotFoundError as exc:
            raise QueryError(
                f"{label} station '{raw}' does not exist, please check the station name"
            ) from exc
        if not exact:
            notices.append(f"Note: '{raw}' was matched to the nearest station '{official}'.")
        resolved.append(official)

    start, end = resolved
    if start == end:
        raise QueryError("Starting station cannot be the same as the ending station")
    return start, end, notices


def process_query(network, text, config):
    """Answer one query and return ``(summary, notices)``.

    Raises:
        QueryError: If the query cannot be answered.
    """
    start, end, notices = resolve_query(network, text)
    source = network.station_to_number[start]
    target = network.station_to_number[end]

    try:
        route = find_route(network.graph, source, target, config)
    except PathNotFoundError as exc:
        raise QueryError(
            f"No route found between '{start}' and '{end}' with the current settings"
        ) from exc
    except PathfindingError as exc:
        raise QueryError(f"Path calculation failed: {exc}") from exc

    try:
        summary = build_route_summary(network, route, config, start, end)
    except FareCalculationError as exc:
        raise QueryError(f"Fare calculation failed: {exc}") from exc
    return summary, notices


def _print_integrity_report(report):
    """Print the result of the data integrity check."""
    print("Data integrity check")
    print("-" * 60)
    if not report["errors"] and not report["warnings"]:
        print("No problems found.")
    for message in report["errors"]:
        print(f"[ERROR] {message}")
    for message in report["warnings"]:
        print(f"[WARNING] {message}")
    status = "PASSED" if report["passed"] else "FAILED"
    print("-" * 60)
    print(f"Result: {status} ({len(report['errors'])} errors, {len(report['warnings'])} warnings)")


def main(argv=None):
    """Run the command-line program.

    Returns:
        int: Process exit code.
    """
    args = build_arg_parser().parse_args(argv)

    try:
        network = SubwayNetwork.from_file()
    except (DataLoadError, NetworkError) as exc:
        print(f"Error: failed to load subway data: {exc}")
        return 1

    if args.check_data:
        report = network.check_integrity()
        _print_integrity_report(report)
        return 0 if report["passed"] else 1

    preferred_lines = None
    if args.line_preference:
        canonical = network.canonical_line(args.line_preference)
        if canonical is None:
            print(f"Warning: line '{args.line_preference}' is not in the network; preference ignored.")
        else:
            preferred_lines = [canonical]

    try:
        config = PathfindingConfig(
            mode=args.mode,
            max_transfers=args.max_transfers,
            preferred_lines=preferred_lines,
        )
    except PathfindingError as exc:
        print(f"Error: {exc}")
        return 1

    print("Beijing Subway Fare Calculator")
    print("Enter a query as 'Starting Station; Ending Station'. Type 'q' to quit.")

    results = []
    while True:
        try:
            text = input("Query> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break

        text = text.strip()
        if not text:
            continue
        if text.lower() in EXIT_COMMANDS:
            break

        try:
            summary, notices = process_query(network, text, config)
        except QueryError as exc:
            print(f"Error: {exc}")
            continue
        except (PathfindingError, NetworkError, FareCalculationError) as exc:
            print(f"Error: {exc}")
            continue
        except Exception as exc:  # last-resort guard to keep the session alive
            print(f"Unexpected error while answering the query: {exc}")
            continue

        for notice in notices:
            print(notice)
        print(render_result(summary, args.format))
        results.append(summary)

        if args.output_file:
            try:
                export_results(results, args.output_file, args.format)
                print(f"Results saved to {args.output_file}")
            except (OSError, ValueError) as exc:
                print(f"Error: could not write output file: {exc}")

    print("Goodbye.")
    return 0
