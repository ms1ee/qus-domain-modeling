"""Command-line interface: argument parsing, input validation and query loop."""

import argparse
import os
import sys

from data_check import check_network, format_integrity_report
from data_loader import DataLoadError, load_subway_data
from fare_calculator import Sum_money  # noqa: F401  (fare is computed in query.run_query)
from network import NetworkError, StationNotFoundError, SubwayNetwork
from pathfinding import PathfindingConfig, VALID_MODES
from query import FareCalculationError, PathCalculationError, run_query
from report import format_report

EXIT_COMMANDS = ("q", "quit", "exit")
FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"


class InputFormatError(ValueError):
    """Raised when a query line does not follow 'Starting Station; Ending Station'."""


def parse_query_input(text):
    """Split a query line into (starting station, ending station) raw strings.

    Accepts the ASCII semicolon and the full-width semicolon as separator.

    Raises:
        InputFormatError: If the line does not contain exactly two non-empty parts.
    """
    parts = text.replace("\uff1b", ";").split(";")
    if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
        raise InputFormatError(FORMAT_MESSAGE)
    return parts[0].strip(), parts[1].strip()


def _resolve(network, raw, label):
    """Resolve a user-entered name to an official station name."""
    try:
        return network.resolve_station(raw)
    except StationNotFoundError as exc:
        raise StationNotFoundError(
            f"{label} station '{raw.strip()}' does not exist, "
            f"please check the station name") from exc


def _write_output(path, content):
    """Write query output to a file (UTF-8), replacing previous content."""
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(content)
        handle.write("\n")


def run_interactive(network, config, output_file=None, output_format="text",
                    input_func=input, out=print):
    """Continuous query loop. Returns the process exit code."""
    out("Beijing Subway fare query system.")
    out("Enter 'Starting Station; Ending Station' to query, or 'quit' to exit.")
    while True:
        try:
            raw = input_func("> ")
        except (EOFError, KeyboardInterrupt):
            out("")
            return 0
        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_COMMANDS:
            return 0

        try:
            start_raw, end_raw = parse_query_input(text)
        except InputFormatError as exc:
            out(f"Error: {exc}")
            continue

        try:
            start = _resolve(network, start_raw, "Starting")
            end = _resolve(network, end_raw, "Ending")
        except StationNotFoundError as exc:
            out(f"Error: {exc}")
            continue

        if start == end:
            out("Error: Starting station cannot be the same as the ending station")
            continue

        try:
            result = run_query(network, start, end, config)
        except (PathCalculationError, FareCalculationError, ValueError) as exc:
            out(f"Error: {exc}")
            continue
        except Exception as exc:  # last-resort guard so the loop keeps running
            out(f"Error: unexpected failure while querying: {exc}")
            continue

        content = format_report(result, output_format)
        out(content)

        if output_file:
            try:
                _write_output(output_file, content)
                out(f"Result written to {output_file}")
            except OSError as exc:
                out(f"Error: cannot write output file '{output_file}': {exc}")


def build_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (command line).")
    parser.add_argument("--output_file", default=None,
                        help="write each query result to this file")
    parser.add_argument("--format", dest="output_format", choices=["text", "json"],
                        default="text", help="output format (default: text)")
    parser.add_argument("--mode", choices=list(VALID_MODES), default="shortest_distance",
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line(s), comma separated, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser


def _parse_preferences(text):
    if not text:
        return []
    return [item.strip() for item in text.split(",") if item.strip()]


def main(argv=None):
    """Program entry point. Returns the process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")

    try:
        data = load_subway_data()
    except DataLoadError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    try:
        network = SubwayNetwork(data)
    except NetworkError as exc:
        print(f"Error: invalid subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        report = check_network(network)
        print(format_integrity_report(report))
        return 0 if report.ok else 1

    preferences = _parse_preferences(args.line_preference)
    known_lines = set(network.line_names())
    unknown = [line for line in preferences if line not in known_lines]
    if unknown:
        print(f"Error: unknown line(s) in --line_preference: {', '.join(unknown)}",
              file=sys.stderr)
        return 2

    config = PathfindingConfig(mode=args.mode, max_transfers=args.max_transfers,
                               preferred_lines=preferences)
    try:
        config.validate()
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    output_file = args.output_file
    if output_file:
        output_file = os.path.abspath(output_file)

    return run_interactive(network, config, output_file=output_file,
                           output_format=args.output_format)
