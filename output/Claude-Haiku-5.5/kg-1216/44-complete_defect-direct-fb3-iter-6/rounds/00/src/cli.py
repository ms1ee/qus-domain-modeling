"""
Command-line interface for the Beijing Subway fare calculation system.

Runs an interactive loop that accepts "Starting Station; Ending Station"
queries, validates them, computes routes and fares, and prints or exports
the results. Command-line options configure the output format, path mode,
transfer limit, line preference and data checks.
"""

import argparse
import sys

from data_loader import DATA_FILE_PATH, DataLoadError, load_subway_data
from network import SubwayNetwork
from pathfinding import DEFAULT_MODE, MODES, PathfindingConfig, ShortestPath
from visualization import build_report, render_json, render_text

INPUT_FORMAT_MESSAGE = (
    "Input format incorrect, please use 'Starting Station; Ending Station' format"
)
EXIT_COMMANDS = ("exit", "quit", "q")
PROMPT = "Enter query ('Starting Station; Ending Station', or 'quit' to exit): "


class QueryError(ValueError):
    """Raised for invalid or unanswerable user queries."""


def _non_negative_int(text):
    """argparse type helper for non-negative integers."""
    try:
        value = int(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be an integer") from exc
    if value < 0:
        raise argparse.ArgumentTypeError("must be non-negative")
    return value


def build_arg_parser():
    """Create the argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (CLI)."
    )
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file")
    parser.add_argument("--format", dest="output_format", choices=("text", "json"),
                        default="text", help="output format (default: text)")
    parser.add_argument("--mode", choices=MODES, default=DEFAULT_MODE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=_non_negative_int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run data integrity check and exit")
    return parser


def parse_args(argv=None):
    """Parse command-line arguments."""
    return build_arg_parser().parse_args(argv)


def parse_query(text):
    """
    Split a raw query into starting and ending station names.

    Raises:
        QueryError: If the input does not follow the 'Start; End' format.
    """
    parts = text.replace("；", ";").split(";")
    if len(parts) != 2:
        raise QueryError(INPUT_FORMAT_MESSAGE)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise QueryError(INPUT_FORMAT_MESSAGE)
    return start, end


def validate_query(network, start, end):
    """
    Standardise station names and check the logical validity of a query.

    Returns:
        tuple: (official start name, official end name)

    Raises:
        QueryError: If a station does not exist or start equals end.
    """
    std_start = network.standardize_station_name(start)
    if std_start is None:
        raise QueryError(
            f"Starting station '{start}' does not exist, please check the station name")
    std_end = network.standardize_station_name(end)
    if std_end is None:
        raise QueryError(
            f"Ending station '{end}' does not exist, please check the station name")
    if std_start == std_end:
        raise QueryError("Starting station cannot be the same as the ending station")
    return std_start, std_end


def run_query(network, start, end, config):
    """
    Compute the route and build the report for validated station names.

    Raises:
        QueryError: If no route exists under the configuration.
        ValueError: If path or fare calculation fails.
    """
    source = network.station_to_number[start]
    target = network.station_to_number[end]
    path = ShortestPath(network.graph, source, config)
    if not path.has_path_to(target):
        raise QueryError(
            f"No route found from '{start}' to '{end}' under the current constraints")
    numbers, edges = path.path_with_edges(target)
    names = [network.number_to_station[n] for n in numbers]
    transfers = path.get_transfer_count(target)
    return build_report(start, end, network, names, edges, transfers, config)


def emit(text, output_file):
    """Print a result and optionally append it to an output file."""
    print(text)
    if output_file:
        try:
            with open(output_file, "a", encoding="utf-8") as handle:
                handle.write(text + "\n\n")
        except OSError as exc:
            print(f"Could not write output file '{output_file}': {exc}", file=sys.stderr)


def run_check_data(network):
    """Run the integrity check, print the report and return an exit code."""
    report = network.check_integrity()
    print(report.format())
    return 0 if report.is_ok else 1


def run_interactive(network, config, args):
    """Run the continuous query loop until the user quits."""
    print("Beijing Subway fare calculator. Type 'quit' to exit.")
    while True:
        try:
            raw = input(PROMPT)
        except (EOFError, KeyboardInterrupt):
            print()
            break
        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_COMMANDS:
            break
        try:
            start, end = parse_query(text)
            start, end = validate_query(network, start, end)
        except QueryError as exc:
            print(f"Error: {exc}")
            continue
        try:
            report = run_query(network, start, end, config)
        except QueryError as exc:
            print(f"Error: {exc}")
            continue
        except (ValueError, TypeError) as exc:
            print(f"Error: calculation failed: {exc}")
            continue
        if args.output_format == "json":
            rendered = render_json(report)
        else:
            rendered = render_text(report)
        emit(rendered, args.output_file)
    print("Goodbye.")
    return 0


def main(argv=None):
    """
    Program entry point.

    Returns:
        int: Process exit code.
    """
    args = parse_args(argv)
    try:
        data = load_subway_data(DATA_FILE_PATH)
        network = SubwayNetwork(data)
    except (DataLoadError, ValueError) as exc:
        print(f"Error: cannot load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        return run_check_data(network)

    if args.line_preference and not network.has_line(args.line_preference):
        print(f"Warning: line '{args.line_preference}' was not found in the network; "
              f"the preference has no effect.")

    try:
        config = PathfindingConfig(
            mode=args.mode,
            max_transfers=args.max_transfers,
            preferred_lines=[args.line_preference] if args.line_preference else [],
        )
    except ValueError as exc:
        print(f"Error: invalid configuration: {exc}", file=sys.stderr)
        return 2

    return run_interactive(network, config, args)
