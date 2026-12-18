"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import sys

from data_integrity import check_data_integrity
from data_loader import DATA_FILE_PATH, DataLoadError, load_subway_data
from network import SubwayNetwork
from path_report import export_to_file, format_json, format_text
from path_service import QueryError, find_route, parse_query_text
from pathfinding import PathfindingConfig

EXIT_COMMANDS = ("q", "quit", "exit")
PROMPT = "Enter 'Starting Station; Ending Station' (or 'quit' to exit): "


def _non_negative_int(value):
    """argparse type: a non-negative integer."""
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"invalid non-negative integer: {value!r}")
    if number < 0:
        raise argparse.ArgumentTypeError("value must be non-negative")
    return number


def build_arg_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="subway_fare",
        description="Beijing Subway route and fare calculator.",
    )
    parser.add_argument(
        "--output_file", default=None,
        help="append each query result to this file as well as printing it",
    )
    parser.add_argument(
        "--format", choices=("text", "json"), default="text",
        help="output format: 'text' (console) or 'json' (structured)",
    )
    parser.add_argument(
        "--mode", choices=PathfindingConfig.MODES, default="comprehensive",
        help="path query mode",
    )
    parser.add_argument(
        "--max_transfers", type=_non_negative_int, default=None,
        help="maximum number of allowed transfers",
    )
    parser.add_argument(
        "--line_preference", default=None,
        help="preferred line(s), e.g. 'Line 1' or 'Line 1,Line 2'",
    )
    parser.add_argument(
        "--check_data", action="store_true",
        help="run the data integrity check and exit",
    )
    return parser


def parse_line_preference(text):
    """Split a comma-separated line preference string into a list of line names."""
    if not text:
        return []
    return [part.strip() for part in text.split(",") if part.strip()]


def run_query_text(network, text, args, preferred):
    """Execute one query given as 'Starting Station; Ending Station' text.

    Returns:
        str: The formatted report (text or JSON according to args.format).

    Raises:
        QueryError: For any input, station, route or calculation error.
    """
    start_raw, end_raw = parse_query_text(text)
    result = find_route(
        network,
        start_raw,
        end_raw,
        mode=args.mode,
        max_transfers=args.max_transfers,
        preferred_lines=preferred,
    )
    if args.format == "json":
        return format_json(result)
    return format_text(result)


def run_interactive(network, args, preferred, input_func=input, out=None):
    """Run the continuous query loop until the user quits or input ends.

    Returns:
        int: Number of successful queries.
    """
    out = out or sys.stdout
    successes = 0
    print("Beijing Subway Fare Calculation System", file=out)
    print("Type 'quit' to exit.", file=out)

    while True:
        try:
            text = input_func(PROMPT)
        except (EOFError, KeyboardInterrupt):
            print("", file=out)
            break

        stripped = text.strip()
        if not stripped:
            continue
        if stripped.lower() in EXIT_COMMANDS:
            break

        try:
            report = run_query_text(network, stripped, args, preferred)
        except QueryError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            continue
        except Exception as exc:  # last-resort guard so the session survives
            print(f"Error: unexpected failure while processing query ({exc})", file=sys.stderr)
            continue

        print(report, file=out)
        successes += 1

        if args.output_file:
            try:
                export_to_file(report, args.output_file)
            except OSError as exc:
                print(f"Error: cannot write output file '{args.output_file}' ({exc})",
                      file=sys.stderr)
    return successes


def main(argv=None):
    """Entry point. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        data = load_subway_data(DATA_FILE_PATH)
        network = SubwayNetwork(data)
    except DataLoadError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        print(f"Error: malformed subway data ({exc})", file=sys.stderr)
        return 1

    if args.check_data:
        report = check_data_integrity(network)
        print(report.format())
        return 0 if report.is_ok else 1

    preferred = parse_line_preference(args.line_preference)
    known_lines = set(network.line_names())
    for line in preferred:
        if line not in known_lines:
            print(f"Warning: line '{line}' is not a known line; preference ignored for it",
                  file=sys.stderr)

    run_interactive(network, args, preferred)
    return 0
