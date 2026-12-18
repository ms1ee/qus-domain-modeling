"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import os
import re
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from data_loader import DataLoadError  # noqa: E402
from data_manager import DataManager  # noqa: E402
from fare_calculator import FareError  # noqa: E402
from pathfinding import MODES, PathfindingConfig, ShortestPath  # noqa: E402
from report import (  # noqa: E402
    format_json,
    format_json_list,
    format_text,
    save_report,
    summarize_route,
)

QUERY_SEPARATORS = re.compile(r"[;；,，]")
LINE_LIST_SEPARATORS = re.compile(r"[,，、;；]")
EXIT_COMMANDS = {"q", "quit", "exit"}
HELP_COMMANDS = {"h", "help", "?"}
INPUT_FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"

HELP_TEXT = """Enter a query as 'Starting Station; Ending Station'
(a comma or Chinese separators are also accepted).
Commands:
  help  - show this help
  q     - quit the program"""


class QueryError(Exception):
    """User-facing error raised while handling a query."""


def build_arg_parser():
    """Create the argument parser."""
    parser = argparse.ArgumentParser(
        prog="subway_fare",
        description="Beijing Subway fare calculation system (interactive CLI).",
    )
    parser.add_argument("--output_file", default=None,
                        help="export query results to this file")
    parser.add_argument("--format", choices=("text", "json"), default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=MODES, default="comprehensive",
                        help="path query mode (default: comprehensive)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line, e.g. 'Line 1' (comma separated for several)")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser


def parse_args(argv=None):
    """Parse and validate command-line arguments."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")
    return args


def parse_query(text):
    """Split a 'Start; End' input into two raw station names.

    Raises:
        QueryError: if the input is not in the expected format.
    """
    parts = [part.strip() for part in QUERY_SEPARATORS.split(text)]
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise QueryError(INPUT_FORMAT_MESSAGE)
    return parts[0], parts[1]


def validate_stations(network, start_raw, end_raw):
    """Standardize and verify both station names.

    Returns:
        (official start name, official end name)

    Raises:
        QueryError: if a station does not exist or both are the same.
    """
    start = network.resolve_station(start_raw)
    if start is None:
        raise QueryError(f"Starting station '{start_raw}' does not exist, please check the station name")
    end = network.resolve_station(end_raw)
    if end is None:
        raise QueryError(f"Ending station '{end_raw}' does not exist, please check the station name")
    if start == end:
        raise QueryError("Starting station cannot be the same as the ending station")
    return start, end


def resolve_line_preference(text, network):
    """Resolve a comma-separated line preference to official line names.

    Raises:
        QueryError: if a line name is unknown.
    """
    if not text:
        return []
    resolved = []
    for part in LINE_LIST_SEPARATORS.split(text):
        part = part.strip()
        if not part:
            continue
        official = network.resolve_line(part)
        if official is None:
            raise QueryError(f"Line '{part}' does not exist, please check the line name")
        if official not in resolved:
            resolved.append(official)
    return resolved


def run_query(network, start, end, mode, max_transfers, preferred):
    """Compute the route between two official station names and summarize it.

    Raises:
        QueryError: if no route satisfies the constraints.
        FareError: if the fare cannot be calculated.
    """
    config = PathfindingConfig(mode=mode, max_transfers=max_transfers, preferred_lines=preferred)
    try:
        finder = ShortestPath(network.graph, network.station_to_number[start], config)
    except ValueError as exc:
        raise QueryError(f"Path calculation failed: {exc}") from exc

    numbers, edges = finder.path_with_edges(network.station_to_number[end])
    if not numbers:
        if max_transfers is not None:
            raise QueryError(
                f"No route from '{start}' to '{end}' within {max_transfers} transfer(s)"
            )
        raise QueryError(f"No route found from '{start}' to '{end}'")

    names = [network.number_to_name[number] for number in numbers]
    return summarize_route(network, start, end, mode, names, edges,
                           max_transfers, preferred)


def process_query(network, text, mode, max_transfers, preferred):
    """Handle one raw query string end to end and return its summary."""
    start_raw, end_raw = parse_query(text)
    start, end = validate_stations(network, start_raw, end_raw)
    return run_query(network, start, end, mode, max_transfers, preferred)


def export_summary(path, fmt, summary, results):
    """Export a result: JSON files hold all session results, text files are appended."""
    if fmt == "json":
        save_report(format_json_list(results) + "\n", path, append=False)
    else:
        save_report(format_text(summary) + "\n\n", path, append=True)


def run_interactive(args, network, preferred):
    """Run the continuous query loop until the user quits or input ends.

    Returns:
        list of summaries produced during the session.
    """
    results = []
    print("Beijing Subway Fare Calculator")
    print("Enter 'Starting Station; Ending Station' ('help' for help, 'q' to quit).")
    while True:
        try:
            raw = input("> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break

        text = raw.strip()
        if not text:
            continue
        lowered = text.lower()
        if lowered in EXIT_COMMANDS:
            break
        if lowered in HELP_COMMANDS:
            print(HELP_TEXT)
            continue

        try:
            summary = process_query(network, text, args.mode, args.max_transfers, preferred)
        except QueryError as exc:
            print(f"Error: {exc}")
            continue
        except FareError as exc:
            print(f"Fare calculation error: {exc}")
            continue
        except Exception as exc:  # safety net so one bad query never ends the session
            print(f"Path calculation error: {exc}")
            continue

        results.append(summary)
        if args.format == "json":
            print(format_json(summary))
        else:
            print(format_text(summary))

        if args.output_file:
            try:
                export_summary(args.output_file, args.format, summary, results)
            except OSError as exc:
                print(f"Error: could not write output file: {exc}")

    print("Goodbye.")
    return results


def run_data_check(manager):
    """Run the integrity check, print the findings and return an exit code."""
    errors, warnings = manager.check_integrity()
    network = manager.network
    print("Data integrity check")
    print(f"Stations: {len(network.station_to_number)}, connections: {network.graph.edge_count}")
    for message in warnings:
        print(f"  WARNING: {message}")
    for message in errors:
        print(f"  ERROR: {message}")
    if errors:
        print("Result: FAILED")
        return 1
    print("Result: PASSED")
    return 0


def main(argv=None):
    """Program entry point. Returns the process exit code."""
    args = parse_args(argv)
    manager = DataManager()
    try:
        network = manager.load()
    except DataLoadError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        return run_data_check(manager)

    try:
        preferred = resolve_line_preference(args.line_preference, network)
    except QueryError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    run_interactive(args, network, preferred)
    return 0


if __name__ == "__main__":
    sys.exit(main())
