"""Command-line interface for the Beijing Subway fare calculation system.

Run with ``python src/main.py``. The program accepts queries in the form
``Starting Station; Ending Station`` in a continuous loop until the user
types ``quit``.
"""

import argparse
import sys

import report
from pathfinding import VALID_MODES, PathfindingConfig
from route_service import RouteError, compute_route
from subway_network import SubwayNetwork

EXIT_COMMANDS = ("quit", "exit", "q")


class InputError(Exception):
    """Raised for malformed or invalid user input."""


def build_parser():
    """Build the argument parser for the CLI."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (Dijkstra-based route planning)."
    )
    parser.add_argument(
        "--output_file",
        default=None,
        help="Append query results to this file.",
    )
    parser.add_argument(
        "--format",
        choices=["text", "json"],
        default="text",
        help="Output format: text or json (default: text).",
    )
    parser.add_argument(
        "--mode",
        choices=list(VALID_MODES),
        default="shortest_distance",
        help="Path query mode (default: shortest_distance).",
    )
    parser.add_argument(
        "--max_transfers",
        type=non_negative_int,
        default=None,
        help="Maximum number of allowed transfers.",
    )
    parser.add_argument(
        "--line_preference",
        default=None,
        help="Preferred line(s), e.g. 'Line 1'. Separate several lines with commas.",
    )
    parser.add_argument(
        "--check_data",
        action="store_true",
        help="Run the data integrity check and exit.",
    )
    return parser


def non_negative_int(value):
    """argparse type: parse a non-negative integer."""
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid integer: {value!r}") from exc
    if number < 0:
        raise argparse.ArgumentTypeError("value must be non-negative")
    return number


def parse_preferred(value):
    """Split a comma-separated line preference string into a list."""
    if not value:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]


def parse_query(text):
    """Parse ``Starting Station; Ending Station`` into two raw names.

    Raises:
        InputError: If the input does not contain exactly one semicolon
            separating two non-empty station names.
    """
    fmt_message = "Input format incorrect, please use 'Starting Station; Ending Station' format"
    if text.count(";") != 1:
        raise InputError(fmt_message)
    start, end = (part.strip() for part in text.split(";"))
    if not start or not end:
        raise InputError(fmt_message)
    return start, end


def resolve_station(network, raw, role):
    """Map user input to a canonical station name or raise ``InputError``."""
    canonical = network.resolve_station(raw)
    if canonical is None:
        message = f"{role} station '{raw}' does not exist, please check the station name"
        suggestions = network.suggest_stations(raw)
        if suggestions:
            message += ". Did you mean: " + ", ".join(suggestions) + "?"
        raise InputError(message)
    return canonical


def process_query(network, text, config, fmt, output_file):
    """Handle one query line: parse, compute, print, and optionally export.

    Returns:
        bool: True if the query succeeded, False otherwise.
    """
    try:
        raw_start, raw_end = parse_query(text)
        start = resolve_station(network, raw_start, "Starting")
        end = resolve_station(network, raw_end, "Ending")
        if start == end:
            raise InputError("Starting station cannot be the same as the ending station")
    except InputError as exc:
        print(f"Error: {exc}")
        return False

    try:
        result = compute_route(network, start, end, config)
    except RouteError as exc:
        print(f"Error: {exc}")
        return False
    except Exception as exc:  # defensive: keep the CLI alive on unexpected failures
        print(f"Error: unexpected failure during path calculation: {exc}")
        return False

    try:
        content = report.render(result, fmt)
    except Exception as exc:
        print(f"Error: failed to render report: {exc}")
        return False

    print()
    print(content)
    print()

    if output_file:
        try:
            file_content = report.format_json(result, indent=None) if fmt == "json" else content
            report.write_report(file_content, output_file)
            print(f"Result appended to {output_file}")
        except OSError as exc:
            print(f"Error: could not write output file: {exc}")
    return True


def run_check(network):
    """Run the data integrity check and print the findings.

    Returns:
        int: 0 if no errors were found, 1 otherwise.
    """
    errors, warnings = network.check_integrity()
    print(f"Stations: {len(network.station_to_number)}")
    print(f"Lines: {len(network.line_names())}")
    print(f"Errors: {len(errors)}, Warnings: {len(warnings)}")
    for msg in errors:
        print(f"ERROR: {msg}")
    for msg in warnings:
        print(f"WARNING: {msg}")
    if not errors and not warnings:
        print("Data integrity check passed.")
    return 1 if errors else 0


def interactive_loop(network, config, fmt, output_file, input_func=input):
    """Run the continuous query loop until the user quits.

    Returns:
        int: Process exit code (always 0 on normal exit).
    """
    print("Enter a query as 'Starting Station; Ending Station' (type 'quit' to exit).")
    while True:
        try:
            text = input_func("> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        text = text.strip()
        if not text:
            continue
        if text.lower() in EXIT_COMMANDS:
            break
        process_query(network, text, config, fmt, output_file)
    return 0


def main(argv=None):
    """CLI entry point.

    Args:
        argv: Optional list of command-line arguments (defaults to sys.argv[1:]).

    Returns:
        int: Process exit code.
    """
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        network = SubwayNetwork.from_file()
    except (OSError, ValueError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        return run_check(network)

    preferred = parse_preferred(args.line_preference)
    known_lines = set(network.line_names())
    for line in preferred:
        if line not in known_lines:
            print(f"Warning: line preference '{line}' is not a known line")

    try:
        config = PathfindingConfig(
            mode=args.mode,
            max_transfers=args.max_transfers,
            preferred_lines=preferred,
        )
    except ValueError as exc:
        parser.error(str(exc))

    print(
        f"Beijing Subway fare calculator ready: {len(network.station_to_number)} stations, "
        f"mode={config.mode}"
    )
    return interactive_loop(network, config, args.format, args.output_file)
