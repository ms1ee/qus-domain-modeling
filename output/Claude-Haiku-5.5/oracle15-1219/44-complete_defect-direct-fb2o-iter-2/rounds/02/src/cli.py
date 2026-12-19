"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import sys

from data_loader import DATA_FILE_PATH
from network import SubwayNetwork
from pathfinding import PathfindingConfig, VALID_MODES
from planner import plan_route
from visualizer import render, write_output

EXIT_WORDS = {"quit", "exit", "q"}
FORMAT_ERROR_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"


def _non_negative_int(value):
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("must be an integer")
    if number < 0:
        raise argparse.ArgumentTypeError("must be non-negative")
    return number


def build_arg_parser():
    """Build the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (shortest path + fare).")
    parser.add_argument("--output_file", default=None,
                        help="export query results to this file")
    parser.add_argument("--format", dest="format", choices=["text", "json"], default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=list(VALID_MODES), default="shortest_distance",
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=_non_negative_int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line name(s), comma separated, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run data integrity check and exit")
    return parser


def parse_query(text):
    """Parse a 'Starting Station; Ending Station' query string.

    Returns:
        tuple[str, str]: The starting and ending station names.

    Raises:
        ValueError: If the format is invalid.
    """
    parts = text.split(";")
    if len(parts) != 2:
        raise ValueError(FORMAT_ERROR_MESSAGE)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise ValueError(FORMAT_ERROR_MESSAGE)
    return start, end


def build_config(args, network):
    """Create a PathfindingConfig from parsed CLI arguments."""
    preferred = []
    if args.line_preference:
        preferred = [item.strip() for item in args.line_preference.split(",") if item.strip()]
        known = set(network.all_lines())
        for line in preferred:
            if line not in known:
                print(f"Warning: line '{line}' is not a known subway line", file=sys.stderr)
    return PathfindingConfig(mode=args.mode, max_transfers=args.max_transfers,
                             preferred_lines=preferred)


def run_query(network, text, config, fmt):
    """Execute one query and return the rendered output."""
    start, end = parse_query(text)
    result = plan_route(network, start, end, config)
    return render(result, fmt)


def run_interactive(network, config, fmt, output_file=None):
    """Run the continuous query loop until the user quits."""
    print("Beijing Subway fare query. Enter 'Starting Station; Ending Station'.")
    print("Type 'quit' to exit.")
    first_write = True

    while True:
        try:
            text = input("Query> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break

        if not text.strip():
            continue
        if text.strip().lower() in EXIT_WORDS:
            break

        try:
            content = run_query(network, text, config, fmt)
        except ValueError as exc:
            # Input format, nonexistent station, logical and no-route errors.
            print(f"Error: {exc}")
            continue
        except Exception as exc:  # Path or fare calculation failure.
            print(f"Error: calculation failed: {exc}")
            continue

        print(content)
        print()

        if output_file:
            try:
                write_output(content + "\n\n", output_file, append=not first_write)
                first_write = False
            except OSError as exc:
                print(f"Error: could not write output file '{output_file}': {exc}")

    return 0


def main(argv=None):
    """CLI entry point. Returns the process exit code."""
    args = build_arg_parser().parse_args(argv)

    try:
        network = SubwayNetwork.from_file(DATA_FILE_PATH)
    except (OSError, ValueError) as exc:
        print(f"Failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        issues = network.check_integrity()
        if issues:
            for issue in issues:
                print(f"Issue: {issue}")
            print(f"Data integrity check finished with {len(issues)} issue(s).")
            return 1
        print("Data integrity check passed.")
        return 0

    try:
        config = build_config(args, network)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    return run_interactive(network, config, args.format, args.output_file)
