"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import sys

from data_loader import DATA_FILE_PATH, DataLoadError, load_subway_data
from data_manager import check_data_integrity, format_check_report
from fare_calculator import Sum_money  # noqa: F401
from models import StationNotFoundError, SubwayNetwork
from path_visualizer import (
    FareCalculationError,
    build_path_summary,
    render_json,
    render_text,
)
from pathfinding import VALID_MODES, PathfindingConfig, PathNotFoundError, ShortestPath

INPUT_FORMAT_ERROR = "Input format incorrect, please use 'Starting Station; Ending Station' format"
EXIT_COMMANDS = ("quit", "exit", "q")
RESULT_SEPARATOR = "-" * 56


def _non_negative_int(value):
    """argparse type: parse a non-negative integer."""
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be an integer") from exc
    if number < 0:
        raise argparse.ArgumentTypeError("must be a non-negative integer")
    return number


def build_arg_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (shortest path + fare).")
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file (JSON uses one object per line)")
    parser.add_argument("--format", choices=("text", "json"), default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=VALID_MODES, default="shortest_distance",
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=_non_negative_int, default=None,
                        help="maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="comma-separated preferred line names, e.g. 'Line 1,Line 2'")
    parser.add_argument("--check_data", action="store_true",
                        help="run data integrity check and exit")
    return parser


def parse_route_input(text):
    """Split 'Starting Station; Ending Station' into two raw names.

    Raises:
        ValueError: If the input does not match the required format.
    """
    if text.count(";") != 1:
        raise ValueError(INPUT_FORMAT_ERROR)
    start_raw, end_raw = [part.strip() for part in text.split(";")]
    if not start_raw or not end_raw:
        raise ValueError(INPUT_FORMAT_ERROR)
    return start_raw, end_raw


def resolve_station(network, raw, label):
    """Standardize a station name against the official names.

    Args:
        label: "Starting" or "Ending", used in the error message.

    Raises:
        StationNotFoundError: If the station does not exist.
    """
    name = network.standardize_name(raw)
    if name is None:
        raise StationNotFoundError(
            f"{label} station '{raw}' does not exist, please check the station name")
    return name


def parse_line_preference(text):
    """Convert the --line_preference argument into a list of line names."""
    if not text:
        return []
    return [part.strip() for part in text.split(",") if part.strip()]


def process_query(network, text, config):
    """Validate a raw query string and compute the route summary.

    Raises:
        ValueError: For format or logical errors.
        StationNotFoundError: For unknown station names.
        PathNotFoundError: If no route satisfies the constraints.
        FareCalculationError: If the fare cannot be computed.
    """
    start_raw, end_raw = parse_route_input(text)
    start_name = resolve_station(network, start_raw, "Starting")
    end_name = resolve_station(network, end_raw, "Ending")
    if start_name == end_name:
        raise ValueError("Starting station cannot be the same as the ending station")

    source = network.resolve(start_name)
    target = network.resolve(end_name)
    finder = ShortestPath(network.graph, source, config)
    numbers, edges = finder.path_with_edges(target)
    transfer_count = finder.get_transfer_count(target)
    names = [network.get_name(number) for number in numbers]
    return build_path_summary(start_name, end_name, config, names, edges, transfer_count)


def _append_to_file(output_file, summary, fmt):
    """Append one query result to the output file."""
    try:
        with open(output_file, "a", encoding="utf-8") as handle:
            if fmt == "json":
                handle.write(render_json(summary, indent=None) + "\n")
            else:
                handle.write(render_text(summary) + "\n" + RESULT_SEPARATOR + "\n")
    except OSError as exc:
        print(f"Error: cannot write output file '{output_file}': {exc}")


def interactive_loop(network, config, fmt, output_file):
    """Run continuous query cycles until the user quits or input ends."""
    print("Beijing Subway Fare Calculation System")
    print("Enter a route as 'Starting Station; Ending Station' (type 'quit' to exit).")
    while True:
        try:
            raw = input("> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break

        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_COMMANDS:
            break

        try:
            summary = process_query(network, text, config)
        except (ValueError, StationNotFoundError) as exc:
            print(f"Error: {exc}")
            continue
        except PathNotFoundError as exc:
            print(f"Path calculation error: {exc}")
            continue
        except FareCalculationError as exc:
            print(f"Fare calculation error: {exc}")
            continue
        except Exception as exc:  # keep the session alive on unexpected failures
            print(f"Unexpected error during query: {exc}")
            continue

        if fmt == "json":
            print(render_json(summary))
        else:
            print(render_text(summary))

        if output_file:
            _append_to_file(output_file, summary, fmt)
    return 0


def main(argv=None):
    """Program entry point. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        data = load_subway_data(DATA_FILE_PATH)
        network = SubwayNetwork(data)
    except (DataLoadError, ValueError, KeyError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        result = check_data_integrity(network)
        print(format_check_report(result))
        return 0 if result.ok else 1

    preferred = parse_line_preference(args.line_preference)
    known_lines = set(network.all_lines())
    for line in preferred:
        if line not in known_lines:
            print(f"Warning: line '{line}' is not found in the network")

    try:
        config = PathfindingConfig(args.mode, args.max_transfers, preferred)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    try:
        return interactive_loop(network, config, args.format, args.output_file)
    except KeyboardInterrupt:
        print()
        return 0
