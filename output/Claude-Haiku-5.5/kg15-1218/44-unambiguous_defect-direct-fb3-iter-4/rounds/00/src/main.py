"""Command-line entry point for the Beijing Subway fare calculation system.

Run from the project root with:
    python src/main.py [--format text|json] [--mode MODE] [--max_transfers N]
                       [--line_preference "Line 1,Line 2"] [--output_file PATH]
                       [--check_data]
"""

import argparse
import re
import sys

from data_loader import DataLoadError
from data_manager import check_data_integrity, format_integrity_report
from network import SubwayNetwork, UnknownStationError
from pathfinding import MODES, PathfindingConfig
from report import export_to_file, format_json, format_text
from route_planner import plan_route

INPUT_FORMAT_MESSAGE = (
    "Input format incorrect, please use 'Starting Station; Ending Station' format")

_QUERY_SPLIT_RE = re.compile(r"[;；,，]")
_LIST_SPLIT_RE = re.compile(r"[,，]")
_EXIT_WORDS = ("q", "quit", "exit")
_HELP_WORDS = ("h", "help", "?")

HELP_TEXT = """Commands:
  <Starting Station>; <Ending Station>   query the route and fare
  help                                   show this help
  quit / exit / q                        leave the program
Separators ';' and ',' (full-width forms accepted) are both valid."""


class InputFormatError(ValueError):
    """Raised when a query string does not contain exactly two station names."""


def parse_query(text):
    """Split a 'Starting Station; Ending Station' string into two names.

    Raises:
        InputFormatError: If the input does not contain exactly two non-empty parts.
    """
    parts = _QUERY_SPLIT_RE.split(text.strip())
    if len(parts) != 2:
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    origin, destination = (part.strip() for part in parts)
    if not origin or not destination:
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    return origin, destination


def parse_line_preference(text):
    """Split a comma-separated list of line names."""
    if not text:
        return []
    return [part.strip() for part in _LIST_SPLIT_RE.split(text) if part.strip()]


def build_arg_parser():
    """Build the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (CLI).")
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file")
    parser.add_argument("--format", choices=("text", "json"), default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=MODES, default="comprehensive",
                        help="path query mode (default: comprehensive)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="comma-separated preferred line names, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run data integrity check and exit")
    return parser


def resolve_stations(network, origin_raw, destination_raw):
    """Standardise and verify both station names.

    Raises:
        UnknownStationError: With a user-facing message if a station is unknown.
    """
    try:
        origin = network.resolve_station(origin_raw)
    except UnknownStationError as exc:
        raise UnknownStationError(
            f"Starting station '{origin_raw}' does not exist, please check the station name") from exc
    try:
        destination = network.resolve_station(destination_raw)
    except UnknownStationError as exc:
        raise UnknownStationError(
            f"Ending station '{destination_raw}' does not exist, please check the station name") from exc
    return origin, destination


def answer_query(network, text, config, output_format):
    """Process one query string and return the rendered output.

    Raises:
        ValueError: For input format, unknown station, identical stations or
            unreachable routes (all with user-facing messages).
    """
    origin_raw, destination_raw = parse_query(text)
    origin, destination = resolve_stations(network, origin_raw, destination_raw)
    result = plan_route(network, origin, destination, config)
    if output_format == "json":
        return format_json(result)
    return format_text(result)


def run_check(network):
    """Run the data integrity check and return a process exit code."""
    report = check_data_integrity(network)
    print(format_integrity_report(report))
    return 0 if report.ok else 1


def main(argv=None):
    """Program entry point. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        network = SubwayNetwork()
    except (DataLoadError, ValueError, KeyError, TypeError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        return run_check(network)

    if args.max_transfers is not None and args.max_transfers < 0:
        print("Error: --max_transfers must be a non-negative integer", file=sys.stderr)
        return 2

    preferred = parse_line_preference(args.line_preference)
    known_lines = set(network.all_lines())
    unknown = [line for line in preferred if line not in known_lines]
    if unknown:
        print(f"Error: unknown line(s) in --line_preference: {', '.join(unknown)}",
              file=sys.stderr)
        return 2

    try:
        config = PathfindingConfig(mode=args.mode, max_transfers=args.max_transfers,
                                   preferred_lines=preferred)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    print("Beijing Subway fare calculation system")
    print(HELP_TEXT)

    while True:
        try:
            text = input("\nQuery> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break

        text = text.strip()
        if not text:
            continue
        lowered = text.lower()
        if lowered in _EXIT_WORDS:
            break
        if lowered in _HELP_WORDS:
            print(HELP_TEXT)
            continue

        try:
            output = answer_query(network, text, config, args.format)
        except ValueError as exc:
            print(f"Error: {exc}")
            continue
        except Exception as exc:  # defensive: path or fare calculation failure
            print(f"Error: calculation failed: {exc}")
            continue

        print(output)

        if args.output_file:
            try:
                export_to_file(output, args.output_file)
                print(f"Result appended to {args.output_file}")
            except OSError as exc:
                print(f"Error: cannot write output file: {exc}")

    print("Goodbye.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
