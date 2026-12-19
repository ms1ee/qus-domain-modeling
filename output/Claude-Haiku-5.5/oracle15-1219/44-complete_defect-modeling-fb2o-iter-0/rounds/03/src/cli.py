"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import sys

from pathfinding import MODE_SHORTEST_DISTANCE, VALID_MODES, PathfindingConfig
from report import FORMAT_TEXT, FORMATS, build_report, write_report_file
from route_service import RouteQueryError, RouteService
from subway_network import SubwayNetwork

EXIT_WORDS = ("quit", "exit", "q")
HELP_WORDS = ("help", "?")
INPUT_FORMAT_HINT = "Input format incorrect, please use 'Starting Station; Ending Station' format"


class InputFormatError(ValueError):
    """Raised when a query line does not follow the 'Start; End' format."""


def parse_query(text):
    """Split a query line of the form 'Starting Station; Ending Station'.

    Returns:
        tuple: (start, end) as raw strings.

    Raises:
        InputFormatError: If the separator count or emptiness is wrong.
    """
    parts = text.split(";")
    if len(parts) != 2:
        raise InputFormatError(INPUT_FORMAT_HINT)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise InputFormatError(INPUT_FORMAT_HINT)
    return start, end


def parse_line_preference(value):
    """Parse a comma-separated line preference string into a list."""
    if not value:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]


def build_parser():
    """Create the argument parser."""
    parser = argparse.ArgumentParser(
        prog="subway_fare",
        description="Beijing Subway fare calculation system (command line).",
    )
    parser.add_argument("--output_file", default=None,
                        help="write each query result to this file (overwritten per query)")
    parser.add_argument("--format", choices=FORMATS, default=FORMAT_TEXT,
                        help="output format: text or json (default: text)")
    parser.add_argument("--mode", choices=VALID_MODES, default=MODE_SHORTEST_DISTANCE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of transfers allowed (default: unlimited)")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line(s), e.g. 'Line 1' or 'Line 1,Line 2'")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser


def build_config(args):
    """Build a PathfindingConfig from parsed CLI arguments."""
    return PathfindingConfig(
        mode=args.mode,
        max_transfers=args.max_transfers,
        preferred_lines=parse_line_preference(args.line_preference),
    )


def print_help():
    """Print usage instructions for interactive mode."""
    print("Enter a query as 'Starting Station; Ending Station'.")
    print("Type 'quit' (or 'exit', 'q') to leave the program.")


def main(argv=None):
    """Program entry point.

    Args:
        argv: Optional list of command-line arguments (defaults to sys.argv[1:]).

    Returns:
        int: Process exit code.
    """
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")

    try:
        network = SubwayNetwork()
    except (OSError, ValueError) as exc:
        print(f"Failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        report = network.check_integrity()
        print(report.format())
        return 0 if report.ok else 1

    try:
        config = build_config(args)
    except ValueError as exc:
        parser.error(str(exc))

    known_lines = set(network.line_names())
    for line in config.preferred_lines:
        if line not in known_lines:
            print(f"Warning: line preference '{line}' is not a known line", file=sys.stderr)

    service = RouteService(network)

    print("Beijing Subway Fare Calculator")
    print("Enter a query as 'Starting Station; Ending Station' (type 'help' for usage).")

    while True:
        try:
            raw = input("Query> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break

        text = raw.strip()
        if not text:
            continue
        lowered = text.lower()
        if lowered in EXIT_WORDS:
            break
        if lowered in HELP_WORDS:
            print_help()
            continue

        try:
            start_raw, end_raw = parse_query(text)
        except InputFormatError as exc:
            print(f"Error: {exc}")
            continue

        try:
            result = service.find_route(start_raw, end_raw, config)
        except RouteQueryError as exc:
            print(f"Error: {exc}")
            continue
        except Exception as exc:  # defensive: unexpected path/fare failures
            print(f"Error: unexpected failure while calculating the route: {exc}")
            continue

        try:
            report = build_report(result, args.format)
        except ValueError as exc:
            print(f"Error: {exc}")
            continue

        print(report.content)

        if args.output_file:
            try:
                write_report_file(report, args.output_file)
                print(f"Result written to {args.output_file}")
            except OSError as exc:
                print(f"Error: could not write output file: {exc}")

    return 0
