"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import sys

import report
from data_loader import DataLoadError
from data_manager import check_data_integrity
from pathfinding import MODE_SHORTEST_DISTANCE, VALID_MODES, PathfindingConfig
from route_service import (
    FareCalculationError,
    InvalidStationError,
    RouteError,
    RouteNotFoundError,
    RouteService,
    SameStationError,
)
from subway_network import SubwayNetwork, SubwayNetworkError

INPUT_FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"
PROMPT = "Enter query ('Starting Station; Ending Station', or 'quit' to exit): "
EXIT_WORDS = {"quit", "exit", "q"}


class InputFormatError(ValueError):
    """Raised when a query is not in 'Starting Station; Ending Station' form."""


def parse_query(text):
    """Split a query string on the semicolon separator.

    Returns:
        tuple: ``(start_name, end_name)`` with surrounding whitespace removed.

    Raises:
        InputFormatError: If the separator is missing/duplicated or a name is empty.
    """
    parts = text.split(";")
    if len(parts) != 2:
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    return start, end


def build_parser():
    """Create the argument parser."""
    parser = argparse.ArgumentParser(
        prog="subway_fare",
        description="Beijing Subway fare calculator and route planner.",
    )
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file")
    parser.add_argument("--format", dest="format", choices=("text", "json"), default="text",
                        help="output format: text or json (default: text)")
    parser.add_argument("--mode", choices=VALID_MODES, default=MODE_SHORTEST_DISTANCE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line name, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run data integrity checks and exit")
    return parser


def _err(message):
    print(message, file=sys.stderr)


def process_query(service, text, config, fmt, output_file):
    """Handle one 'Start; End' query. Returns True on success."""
    try:
        start, end = parse_query(text)
    except InputFormatError as exc:
        _err(str(exc))
        return False

    try:
        result = service.query(start, end, config)
    except InvalidStationError as exc:
        _err(str(exc))
        return False
    except SameStationError as exc:
        _err(str(exc))
        return False
    except RouteNotFoundError as exc:
        _err(str(exc))
        return False
    except FareCalculationError as exc:
        _err(f"Fare calculation exception: {exc}")
        return False
    except RouteError as exc:
        _err(f"Path calculation exception: {exc}")
        return False
    except Exception as exc:  # defensive: never crash the interactive loop
        _err(f"Unexpected error while calculating the route: {exc}")
        return False

    try:
        rendered = report.render(result, fmt)
    except Exception as exc:
        _err(f"Report generation error: {exc}")
        return False
    print(rendered)

    if output_file:
        try:
            report.write_report(report.render(result, fmt, pretty=False), output_file)
        except (OSError, ValueError) as exc:
            _err(f"Could not write output file '{output_file}': {exc}")
    return True


def main(argv=None):
    """Program entry point. Returns the process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be non-negative")

    try:
        network = SubwayNetwork.from_file()
    except (DataLoadError, SubwayNetworkError) as exc:
        _err(f"Failed to load subway data: {exc}")
        return 1

    if args.check_data:
        integrity = check_data_integrity(network)
        print(integrity.format_text())
        return 0 if integrity.is_ok() else 1

    preferred = []
    if args.line_preference:
        line = network.standardize_line(args.line_preference)
        if line is None:
            _err(f"Line preference '{args.line_preference}' does not exist. "
                 f"Available lines: {', '.join(network.line_names())}")
            return 2
        preferred.append(line)

    try:
        config = PathfindingConfig(mode=args.mode, max_transfers=args.max_transfers,
                                   preferred_lines=preferred)
    except ValueError as exc:
        _err(str(exc))
        return 2

    service = RouteService(network)
    print("Beijing Subway fare calculator. Type 'quit' to exit.")
    while True:
        try:
            text = input(PROMPT)
        except (EOFError, KeyboardInterrupt):
            print()
            break
        text = text.strip()
        if not text:
            continue
        if text.lower() in EXIT_WORDS:
            break
        process_query(service, text, config, args.format, args.output_file)
    return 0
