"""Command-line interface: argument parsing, input validation and the query loop."""

import argparse
import sys

from data_loader import DATA_FILE_PATH, DataLoadError
from data_manager import SubwayNetwork
from pathfinding import (
    MODE_SHORTEST_DISTANCE,
    VALID_MODES,
    PathfindingConfig,
    PathNotFoundError,
)
from route_service import RouteError, query_route
from visualizer import render_json, render_text, write_output

INPUT_FORMAT_ERROR = "Input format incorrect, please use 'Starting Station; Ending Station' format"
QUIT_COMMANDS = ("q", "quit", "exit")


class InputError(ValueError):
    """Raised when user input fails format, existence or logical validation."""


def non_negative_int(text):
    """argparse type: parse a non-negative integer."""
    try:
        value = int(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid integer value: {text!r}") from exc
    if value < 0:
        raise argparse.ArgumentTypeError("value must be non-negative")
    return value


def build_parser():
    """Create the argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (shortest path + fare)."
    )
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file")
    parser.add_argument("--format", choices=("text", "json"), default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=VALID_MODES, default=MODE_SHORTEST_DISTANCE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=non_negative_int, default=None,
                        help="maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line(s), comma separated, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser


def parse_line_preference(text):
    """Split a comma-separated line preference string into a list."""
    if not text:
        return []
    return [item.strip() for item in text.split(",") if item.strip()]


def parse_query(text):
    """Split 'Starting Station; Ending Station' into its two parts.

    Raises:
        InputError: If the format is not exactly two non-empty parts separated by ';'.
    """
    if text.count(";") != 1:
        raise InputError(INPUT_FORMAT_ERROR)
    start, end = (part.strip() for part in text.split(";"))
    if not start or not end:
        raise InputError(INPUT_FORMAT_ERROR)
    return start, end


def resolve_station(network, raw_name, role):
    """Standardise a user-supplied station name against the official names.

    Args:
        role: "Starting" or "Ending", used in the error message.

    Raises:
        InputError: If the station does not exist.
    """
    official = network.find_station(raw_name)
    if official is None:
        raise InputError(
            f"{role} station '{raw_name}' does not exist, please check the station name"
        )
    return official


def process_query(network, text, args, config):
    """Validate one query string, compute the route and render the result.

    Returns:
        str: Rendered output in the requested format.
    """
    start_raw, end_raw = parse_query(text)
    start = resolve_station(network, start_raw, "Starting")
    end = resolve_station(network, end_raw, "Ending")
    if start == end:
        raise InputError("Starting station cannot be the same as the ending station")

    result = query_route(network, start, end, config)
    return render_json(result) if args.format == "json" else render_text(result)


def run_check(network, output=sys.stdout):
    """Run the data integrity check and print the report.

    Returns:
        int: 0 if the data passed, 1 otherwise.
    """
    report = network.check_integrity()
    print(report.format(), file=output)
    return 0 if report.ok else 1


def build_config(args):
    """Create a PathfindingConfig from parsed command-line arguments."""
    return PathfindingConfig(
        mode=args.mode,
        max_transfers=args.max_transfers,
        preferred_lines=parse_line_preference(args.line_preference),
    )


def interactive_loop(network, args, config, input_func=input, output=sys.stdout):
    """Run the continuous query loop until the user quits.

    Returns:
        int: Exit code (0 on normal termination).
    """
    print("Beijing Subway fare calculator.", file=output)
    print("Enter a query as 'Starting Station; Ending Station' (or 'q' to quit).", file=output)

    while True:
        try:
            text = input_func("> ")
        except (EOFError, KeyboardInterrupt):
            print(file=output)
            break

        text = text.strip()
        if not text:
            continue
        if text.lower() in QUIT_COMMANDS:
            break

        try:
            rendered = process_query(network, text, args, config)
        except InputError as exc:
            print(f"Error: {exc}", file=output)
            continue
        except (RouteError, PathNotFoundError) as exc:
            print(f"Error: path calculation failed: {exc}", file=output)
            continue
        except Exception as exc:  # keep the service alive for unexpected failures
            print(f"Unexpected error while processing the query: {exc}", file=output)
            continue

        print(rendered, file=output)

        if args.output_file:
            try:
                write_output(rendered, args.output_file)
            except OSError as exc:
                print(f"Error: cannot write output file: {exc}", file=output)

    print("Goodbye.", file=output)
    return 0


def main(argv=None):
    """Program entry point.

    Returns:
        int: Process exit code.
    """
    args = build_parser().parse_args(argv)

    try:
        network = SubwayNetwork.from_file(DATA_FILE_PATH)
    except DataLoadError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        return run_check(network)

    config = build_config(args)
    for line in config.preferred_lines:
        if line not in network.line_names():
            print(f"Warning: preferred line '{line}' is not in the network", file=sys.stderr)

    return interactive_loop(network, args, config)
