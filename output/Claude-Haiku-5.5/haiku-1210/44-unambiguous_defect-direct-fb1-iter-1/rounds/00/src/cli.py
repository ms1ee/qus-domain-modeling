"""
Command-line interface for the Beijing Subway fare calculation system.

Supports interactive continuous queries in the form
"Starting Station; Ending Station" (';', '；', ',' or '，' are accepted as separators),
plus the following command-line options:
  --output_file, --format, --mode, --max_transfers, --line_preference, --check_data
"""

import argparse
import re
import sys

from data_loader import load_subway_data, SubwayDataError
from data_manager import format_integrity_report, run_integrity_check
from fare_calculator import FareCalculationError
from models import SubwayNetwork, UnknownStationError
from path_report import find_route, format_report, write_report
from pathfinding import (
    MODE_COMPREHENSIVE,
    PathfindingConfig,
    PathNotFoundError,
    VALID_MODES,
)

QUERY_SEPARATOR_PATTERN = re.compile(r"[;；,，]")
EXIT_COMMANDS = {"quit", "exit", "q"}
INPUT_FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"


class InputFormatError(ValueError):
    """Raised when a query string does not follow the expected format."""


def _non_negative_int(value):
    """argparse type for non-negative integers."""
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid integer value: {value!r}") from exc
    if number < 0:
        raise argparse.ArgumentTypeError("value must be zero or positive")
    return number


def build_arg_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation and route query system.")
    parser.add_argument("--output_file", default=None,
                        help="write query results to this file")
    parser.add_argument("--format", choices=["text", "json"], default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=list(VALID_MODES), default=MODE_COMPREHENSIVE,
                        help="path query mode (default: comprehensive)")
    parser.add_argument("--max_transfers", type=_non_negative_int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line(s), comma separated, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser


def parse_query(text):
    """
    Split a query "Starting Station; Ending Station" into two station names.

    Raises:
        InputFormatError: if the text does not contain exactly two non-empty parts.
    """
    parts = QUERY_SEPARATOR_PATTERN.split(text)
    if len(parts) != 2:
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    return start, end


def validate_stations(network, start_text, end_text):
    """
    Standardise and verify the two station names.

    Returns:
        tuple: (official start name, official end name)

    Raises:
        UnknownStationError: a station does not exist.
        ValueError: start and end are the same station.
    """
    start = network.resolve_name(start_text)
    if start is None:
        raise UnknownStationError(
            f"Starting station '{start_text}' does not exist, please check the station name")
    end = network.resolve_name(end_text)
    if end is None:
        raise UnknownStationError(
            f"Ending station '{end_text}' does not exist, please check the station name")
    if start == end:
        raise ValueError("Starting station cannot be the same as the ending station")
    return start, end


def resolve_preferred_lines(text, network):
    """Turn the --line_preference argument into a list of known line names."""
    if not text:
        return []
    known = {name.casefold(): name for name in network.all_lines()}
    result = []
    for raw in text.split(","):
        raw = raw.strip()
        if not raw:
            continue
        canonical = known.get(raw.casefold())
        if canonical is None:
            print(f"Warning: line '{raw}' is not in the network, preference ignored",
                  file=sys.stderr)
            continue
        if canonical not in result:
            result.append(canonical)
    return result


def run_query(network, text, config, fmt):
    """
    Execute one query and render its result.

    Returns:
        tuple: (rendered report text, PathResult)

    Raises:
        InputFormatError, UnknownStationError, ValueError, PathNotFoundError,
        FareCalculationError
    """
    start_text, end_text = parse_query(text)
    start, end = validate_stations(network, start_text, end_text)
    result = find_route(network, start, end, config)
    return format_report(result, fmt), result


def run_interactive(network, config, fmt, output_file):
    """Run the continuous query loop. Returns the process exit code."""
    prompt = "Enter query ('Starting Station; Ending Station', 'quit' to exit): "
    first_write = True
    while True:
        try:
            raw = input(prompt)
        except EOFError:
            print()
            break
        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_COMMANDS:
            break

        try:
            rendered, _result = run_query(network, text, config, fmt)
        except InputFormatError as exc:
            print(f"Error: {exc}")
            continue
        except UnknownStationError as exc:
            print(f"Error: {exc}")
            continue
        except PathNotFoundError as exc:
            print(f"Path calculation error: {exc}")
            continue
        except FareCalculationError as exc:
            print(f"Fare calculation error: {exc}")
            continue
        except ValueError as exc:
            print(f"Error: {exc}")
            continue
        except Exception as exc:  # defensive: keep the session alive
            print(f"Unexpected error while processing query: {exc}")
            continue

        print(rendered)
        if output_file:
            try:
                write_report(rendered, output_file, append=not first_write)
                first_write = False
                print(f"Result written to {output_file}")
            except OSError as exc:
                print(f"Error: cannot write output file: {exc}")
    return 0


def main(argv=None):
    """Entry point for the CLI. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        data = load_subway_data()
        network = SubwayNetwork.from_data(data)
    except SubwayDataError as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        report = run_integrity_check(network)
        print(format_integrity_report(report))
        return 0 if report.ok else 1

    preferred = resolve_preferred_lines(args.line_preference, network)
    try:
        config = PathfindingConfig(mode=args.mode, max_transfers=args.max_transfers,
                                   preferred_lines=preferred)
    except ValueError as exc:
        print(f"Error: invalid configuration: {exc}", file=sys.stderr)
        return 2

    print("Beijing Subway Fare Calculation System")
    print(f"Stations loaded: {len(network.station_to_number)}, "
          f"connections: {network.graph.num_edges}")
    try:
        return run_interactive(network, config, args.format, args.output_file)
    except KeyboardInterrupt:
        print()
        return 130
