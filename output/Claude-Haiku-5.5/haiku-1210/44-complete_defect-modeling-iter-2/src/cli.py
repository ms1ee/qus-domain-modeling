"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import difflib
import sys

from network import DataManager
from data_loader import DataLoadError
from pathfinding import DEFAULT_MODE, VALID_MODES, PathfindingConfig
from report import SUPPORTED_FORMATS, build_report
from route_service import RouteQueryError, RouteService

EXIT_WORDS = ("q", "quit", "exit")
PROMPT = "Enter 'Starting Station; Ending Station' (or 'q' to quit): "
FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"


class InputError(Exception):
    """Raised for invalid user input (format, station names, logic)."""


def build_arg_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (CLI)."
    )
    parser.add_argument("--output_file", default=None,
                        help="Append query results to this file.")
    parser.add_argument("--format", choices=SUPPORTED_FORMATS, default="text",
                        help="Output format: text or json (default: text).")
    parser.add_argument("--mode", choices=VALID_MODES, default=DEFAULT_MODE,
                        help="Path query mode (default: shortest_distance).")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="Maximum number of allowed transfers.")
    parser.add_argument("--line_preference", default=None,
                        help="Preferred line name, e.g. 'Line 1'.")
    parser.add_argument("--check_data", action="store_true",
                        help="Run data integrity check and exit.")
    return parser


def parse_query(text):
    """Split 'Starting Station; Ending Station' into two stripped names.

    Raises:
        InputError: If the format is incorrect.
    """
    parts = text.split(";")
    if len(parts) != 2:
        raise InputError(FORMAT_MESSAGE)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise InputError(FORMAT_MESSAGE)
    return start, end


def resolve_station(network, name, role):
    """Standardise a station name, raising InputError if it does not exist."""
    standard = network.find_station_name(name)
    if standard is None:
        message = f"{role} station '{name}' does not exist, please check the station name"
        suggestions = difflib.get_close_matches(name, network.station_names(), n=3, cutoff=0.6)
        if suggestions:
            message += f". Did you mean: {', '.join(suggestions)}?"
        raise InputError(message)
    return standard


def export_report(report, output_file):
    """Append a report to the output file."""
    with open(output_file, "a", encoding="utf-8") as handle:
        handle.write(report.content)
        handle.write("\n\n")


def process_query(network, service, text, config, output_format, output_file, out):
    """Handle one 'start; end' query end-to-end."""
    start, end = parse_query(text)
    start = resolve_station(network, start, "Starting")
    end = resolve_station(network, end, "Ending")
    if start == end:
        raise InputError("Starting station cannot be the same as the ending station")
    result = service.find_route(start, end, config)
    report = build_report(result, output_format)
    print(report.content, file=out)
    if output_file:
        export_report(report, output_file)


def run_check(network, out):
    """Run data integrity checks and print the outcome.

    Returns:
        0 if no issues were found, 1 otherwise.
    """
    issues = network.check_integrity()
    if not issues:
        print(f"Data integrity check passed: {network.node_count} stations, "
              f"{network.edge_count} connections.", file=out)
        return 0
    print(f"Data integrity check found {len(issues)} issue(s):", file=out)
    for issue in issues:
        print(f"  - {issue}", file=out)
    return 1


def interactive_loop(network, config, output_format, output_file, out=None, err=None):
    """Read queries until the user quits. Returns when finished."""
    out = out if out is not None else sys.stdout
    err = err if err is not None else sys.stderr
    service = RouteService(network)
    while True:
        try:
            raw = input(PROMPT)
        except (EOFError, KeyboardInterrupt):
            print(file=out)
            break
        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_WORDS:
            break
        try:
            process_query(network, service, text, config, output_format, output_file, out)
        except (InputError, RouteQueryError) as exc:
            print(f"Error: {exc}", file=err)
        except OSError as exc:
            print(f"Error: could not write output file: {exc}", file=err)
        except Exception as exc:  # pragma: no cover - safety net for unexpected failures
            print(f"Error: unexpected failure while computing the route: {exc}", file=err)


def main(argv=None):
    """CLI entry point. Returns the process exit code."""
    args = build_arg_parser().parse_args(argv)

    try:
        network = DataManager().load()
    except DataLoadError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        return run_check(network, sys.stdout)

    if args.max_transfers is not None and args.max_transfers < 0:
        print("Error: --max_transfers must be a non-negative integer", file=sys.stderr)
        return 2

    preferred = []
    if args.line_preference:
        if args.line_preference in network.line_names():
            preferred = [args.line_preference]
        else:
            print(f"Warning: unknown line preference '{args.line_preference}', ignoring it",
                  file=sys.stderr)

    try:
        config = PathfindingConfig(mode=args.mode, max_transfers=args.max_transfers,
                                   preferred_lines=preferred)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    print("Beijing Subway Fare Calculation System")
    print("Type 'q' to quit.")
    interactive_loop(network, config, args.format, args.output_file)
    return 0
