"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import re
import sys

from data_loader import DATA_FILE_PATH, load_subway_data
from data_manager import DataManager
from fare_calculator import Sum_money  # noqa: F401  (fare is computed in path_report)
from path_report import build_summary, export_report, format_text, to_json_text
from pathfinding import MODES, MODE_SHORTEST_DISTANCE, PathfindingConfig
from pathfinding import PathNotFoundError, compute_route
from subway_network import StationNotFoundError, SubwayNetwork


INPUT_FORMAT_ERROR = "Input format incorrect, please use 'Starting Station; Ending Station' format"
EXIT_WORDS = ("q", "quit", "exit")
SEPARATOR_PATTERN = re.compile(r"[;,，；]")


class QueryFormatError(ValueError):
    """Raised when a query line cannot be parsed into two station names."""


def parse_query(text):
    """Split a query line of the form ``Starting Station; Ending Station``.

    Both ';' and ',' (including full-width variants) are accepted as separators.

    Returns:
        (start, end) tuple of stripped station names.

    Raises:
        QueryFormatError: if the input does not contain exactly two names.
    """
    parts = SEPARATOR_PATTERN.split(text)
    if len(parts) != 2:
        raise QueryFormatError(INPUT_FORMAT_ERROR)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise QueryFormatError(INPUT_FORMAT_ERROR)
    return start, end


def _non_negative_int(value):
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be an integer") from exc
    if number < 0:
        raise argparse.ArgumentTypeError("must not be negative")
    return number


def _parse_preferences(value):
    if not value:
        return []
    return [item.strip() for item in re.split(r"[,，;；]", value) if item.strip()]


def parse_args(argv=None):
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (interactive CLI).")
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file")
    parser.add_argument("--format", dest="output_format", choices=("text", "json"),
                        default="text", help="output format (default: text)")
    parser.add_argument("--mode", choices=MODES, default=MODE_SHORTEST_DISTANCE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=_non_negative_int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help='preferred line(s), e.g. "Line 1" or "Line 1,Line 2"')
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    args = parser.parse_args(argv)
    args.preferred_lines = _parse_preferences(args.line_preference)
    return args


def handle_query(network, text, config, args):
    """Process one query line and print the result.

    Returns:
        bool: True if a route was successfully reported.
    """
    try:
        start_input, end_input = parse_query(text)
    except QueryFormatError as exc:
        print(exc)
        return False

    try:
        start_name, start_exact = network.resolve_station(start_input)
    except StationNotFoundError:
        print(f"Starting station '{start_input}' does not exist, please check the station name")
        return False
    try:
        end_name, end_exact = network.resolve_station(end_input)
    except StationNotFoundError:
        print(f"Ending station '{end_input}' does not exist, please check the station name")
        return False

    if not start_exact:
        print(f"Starting station '{start_input}' matched to nearest station '{start_name}'")
    if not end_exact:
        print(f"Ending station '{end_input}' matched to nearest station '{end_name}'")

    if start_name == end_name:
        print("Starting station cannot be the same as the ending station")
        return False

    try:
        route = compute_route(network.graph, network.number_of(start_name),
                              network.number_of(end_name), config)
    except PathNotFoundError:
        if config.max_transfers is not None:
            print("No route found within the transfer limit, try increasing --max_transfers")
        else:
            print("No route found between these stations")
        return False
    except Exception as exc:  # defensive: path calculation exception handling
        print(f"Path calculation error: {exc}")
        return False

    try:
        summary = build_summary(network, route, start_name, end_name, config.mode)
    except Exception as exc:  # defensive: fare calculation exception handling
        print(f"Fare calculation error: {exc}")
        return False

    if args.output_format == "json":
        output = to_json_text(summary)
    else:
        output = format_text(summary)
    print(output)

    if args.output_file:
        try:
            export_report(output, args.output_file)
            print(f"Result appended to {args.output_file}")
        except OSError as exc:
            print(f"Could not write output file: {exc}")
    return True


def run_interactive(network, config, args):
    """Run the continuous query loop until the user quits or input ends."""
    print("Beijing Subway fare calculator. Enter 'Starting Station; Ending Station'.")
    print("Type 'q' to quit.")
    while True:
        try:
            line = input("Query> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        text = line.strip()
        if not text:
            continue
        if text.lower() in EXIT_WORDS:
            break
        handle_query(network, text, config, args)
    print("Goodbye.")


def main(argv=None):
    """CLI entry point. Returns the process exit status."""
    args = parse_args(argv)

    try:
        data = load_subway_data(DATA_FILE_PATH)
    except (OSError, ValueError) as exc:
        print(f"Error: could not load subway data: {exc}", file=sys.stderr)
        return 1

    try:
        network = SubwayNetwork(data)
    except Exception as exc:
        print(f"Error: could not build subway network: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        report = DataManager(network).check_integrity()
        print(report.format())
        return 0 if report.ok else 1

    known_lines = set(network.line_names())
    for line in args.preferred_lines:
        if line not in known_lines:
            print(f"Warning: line '{line}' is not a known subway line", file=sys.stderr)

    try:
        config = PathfindingConfig(mode=args.mode, max_transfers=args.max_transfers,
                                   preferred_lines=args.preferred_lines)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    run_interactive(network, config, args)
    return 0
