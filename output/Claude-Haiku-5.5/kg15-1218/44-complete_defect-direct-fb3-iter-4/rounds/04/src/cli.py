"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import sys

from data_loader import load_subway_data, DATA_FILE_PATH  # noqa: F401 (re-exported for users)
from network import SubwayNetwork
from pathfinding import PathfindingConfig, VALID_MODES, MODE_SHORTEST_DISTANCE
from route_report import (
    RouteError,
    format_json,
    format_text,
    plan_route,
    write_report,
)

INPUT_FORMAT_HINT = "Input format incorrect, please use 'Starting Station; Ending Station' format"
EXIT_COMMANDS = ("quit", "exit", "q")
OUTPUT_FORMATS = ("text", "json")


class QueryInputError(ValueError):
    """Raised when a user query is malformed or refers to invalid stations."""


def parse_query(text):
    """Split a 'Starting Station; Ending Station' query into two raw names.

    Both the ASCII semicolon and the full-width Chinese semicolon are accepted.

    Raises:
        QueryInputError: If the format is incorrect.
    """
    normalized = text.strip().replace("；", ";")
    parts = normalized.split(";")
    if len(parts) != 2:
        raise QueryInputError(INPUT_FORMAT_HINT)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise QueryInputError(INPUT_FORMAT_HINT)
    return start, end


def validate_query(network, start_text, end_text):
    """Standardize station names and check logical constraints.

    Returns:
        tuple: (official start name, official end name).

    Raises:
        QueryInputError: If a station does not exist or start equals end.
    """
    start = network.standardize_station(start_text)
    if start is None:
        raise QueryInputError(
            f"Starting station '{start_text}' does not exist, please check the station name")
    end = network.standardize_station(end_text)
    if end is None:
        raise QueryInputError(
            f"Ending station '{end_text}' does not exist, please check the station name")
    if start == end:
        raise QueryInputError("Starting station cannot be the same as the ending station")
    return start, end


def build_parser():
    """Create the argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (interactive CLI).")
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file")
    parser.add_argument("--format", dest="format", choices=OUTPUT_FORMATS, default="text",
                        help="output format: text or json (default: text)")
    parser.add_argument("--mode", choices=VALID_MODES, default=MODE_SHORTEST_DISTANCE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run data integrity checks and exit")
    return parser


def build_config(network, args):
    """Create a PathfindingConfig from parsed arguments.

    Raises:
        ValueError: If an argument value is invalid.
    """
    preferred = []
    if args.line_preference:
        resolved = network.resolve_line(args.line_preference)
        if resolved is None:
            raise ValueError(f"line '{args.line_preference}' does not exist in the network data")
        preferred = [resolved]
    return PathfindingConfig(mode=args.mode, max_transfers=args.max_transfers,
                             preferred_lines=preferred)


def print_integrity_report(report, out):
    """Print integrity check results. Returns 0 if there are no errors, otherwise 1."""
    out.write("Subway data integrity check\n")
    for message in report["info"]:
        out.write(f"[INFO] {message}\n")
    for message in report["warnings"]:
        out.write(f"[WARNING] {message}\n")
    for message in report["errors"]:
        out.write(f"[ERROR] {message}\n")
    if report["errors"]:
        out.write(f"Check finished with {len(report['errors'])} error(s) and "
                  f"{len(report['warnings'])} warning(s).\n")
        return 1
    out.write(f"Check passed with {len(report['warnings'])} warning(s).\n")
    return 0


def render_query(network, query_text, config, output_format):
    """Process one query text and return the rendered report.

    Raises:
        QueryInputError, RouteError, ValueError: For user-facing failures.
    """
    start_text, end_text = parse_query(query_text)
    start, end = validate_query(network, start_text, end_text)
    result = plan_route(network, start, end, config)
    if output_format == "json":
        return format_json(result)
    return format_text(result)


def run_interactive(network, config, output_format="text", output_file=None,
                    input_func=input, out=None, err=None):
    """Run the continuous query loop until the user quits or input ends.

    Returns:
        int: Process exit code (0 on normal termination).
    """
    out = out or sys.stdout
    err = err or sys.stderr
    out.write("Beijing Subway fare calculator. Enter 'Starting Station; Ending Station'.\n")
    out.write("Type 'quit' to exit.\n")

    while True:
        try:
            raw = input_func("Query> ")
        except (EOFError, KeyboardInterrupt):
            out.write("\n")
            return 0
        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_COMMANDS:
            return 0
        try:
            rendered = render_query(network, text, config, output_format)
        except QueryInputError as exc:
            err.write(f"Error: {exc}\n")
            continue
        except RouteError as exc:
            err.write(f"Error: {exc}\n")
            continue
        except ValueError as exc:
            err.write(f"Error: {exc}\n")
            continue
        except Exception as exc:  # defensive: never let one query stop the session
            err.write(f"Unexpected error while processing query: {exc}\n")
            continue

        out.write(rendered + "\n\n")
        if output_file:
            try:
                write_report(rendered + "\n\n", output_file, append=True)
            except OSError as exc:
                err.write(f"Error: could not write output file '{output_file}': {exc}\n")


def main(argv=None):
    """CLI entry point.

    Args:
        argv: Optional list of command-line arguments (defaults to sys.argv[1:]).

    Returns:
        int: Exit code.
    """
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        data = load_subway_data()
        network = SubwayNetwork(data)
    except (OSError, ValueError) as exc:
        sys.stderr.write(f"Error: failed to load subway data: {exc}\n")
        return 1

    if args.check_data:
        report = network.check_integrity()
        return print_integrity_report(report, sys.stdout)

    try:
        config = build_config(network, args)
    except ValueError as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 2

    return run_interactive(network, config, output_format=args.format,
                           output_file=args.output_file)
