"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import sys

import path_report
from fare_calculator import Sum_money  # noqa: F401  (re-exported for convenience)
from pathfinding import VALID_MODES, PathfindingConfig, ShortestPath
from subway_network import SubwayNetwork

FORMAT_ERROR_MSG = "Input format incorrect, please use 'Starting Station; Ending Station' format"
EXIT_WORDS = ("quit", "exit", "q")


class QueryError(Exception):
    """Raised for user-facing query problems (input, station, route, calculation)."""


def build_parser():
    """Create the argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (CLI)."
    )
    parser.add_argument("--output_file", default=None,
                        help="Append query results to this file.")
    parser.add_argument("--format", choices=("text", "json"), default="text",
                        help="Output format (default: text).")
    parser.add_argument("--mode", choices=VALID_MODES, default="shortest_distance",
                        help="Path query mode (default: shortest_distance).")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="Maximum number of transfers allowed.")
    parser.add_argument("--line_preference", default=None,
                        help="Preferred line(s), e.g. 'Line 1' (comma separated for several).")
    parser.add_argument("--check_data", action="store_true",
                        help="Run data integrity checks and exit.")
    return parser


def parse_query(text):
    """Split 'Starting Station; Ending Station' into two stripped names.

    Raises:
        QueryError: If the format is invalid.
    """
    if text.count(";") != 1:
        raise QueryError(FORMAT_ERROR_MSG)
    start, end = (part.strip() for part in text.split(";"))
    if not start or not end:
        raise QueryError(FORMAT_ERROR_MSG)
    return start, end


def resolve_stations(network, start_input, end_input):
    """Standardize station names and validate them.

    Returns:
        tuple: Official (start, end) station names.

    Raises:
        QueryError: On unknown stations or identical start and end.
    """
    start = network.standardize_station(start_input)
    if start is None:
        raise QueryError(
            f"Starting station '{start_input}' does not exist, please check the station name"
        )
    end = network.standardize_station(end_input)
    if end is None:
        raise QueryError(
            f"Ending station '{end_input}' does not exist, please check the station name"
        )
    if start == end:
        raise QueryError("Starting station cannot be the same as the ending station")
    return start, end


def run_query(network, start, end, config):
    """Compute the route between two official station names and build the summary.

    Raises:
        QueryError: If no route exists or the calculation fails.
    """
    try:
        src = network.number_of(start)
        dst = network.number_of(end)
        sp = ShortestPath(network.graph, src, config)
    except (KeyError, ValueError) as exc:
        raise QueryError(f"Path calculation error: {exc}") from exc

    if not sp.has_path_to(dst):
        raise QueryError(
            f"No route found between '{start}' and '{end}' under the current settings"
        )
    stations, edges = sp.path_with_edges(dst)
    transfers = sp.get_transfer_count(dst)
    try:
        return path_report.build_route_summary(
            network, start, end, stations, edges, transfers, config.mode
        )
    except ValueError as exc:
        raise QueryError(str(exc)) from exc


def parse_line_preference(value):
    """Convert the --line_preference argument into a list of line names."""
    if not value:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]


def print_check_report(network):
    """Run and print integrity checks. Returns the exit status."""
    errors, warnings = network.check_data()
    print(f"Stations: {len(network.stations)}, connections: {len(network.connections)}, "
          f"lines: {len(network.all_lines())}")
    for msg in warnings:
        print(f"WARNING: {msg}")
    for msg in errors:
        print(f"ERROR: {msg}")
    if errors:
        print("Data integrity check FAILED.")
        return 1
    print("Data integrity check passed.")
    return 0


def write_output_file(path, content):
    """Append content to the output file."""
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(content)
        fh.write("\n")


def main(argv=None):
    """Program entry point. Returns the process exit status."""
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        network = SubwayNetwork()
    except (OSError, ValueError) as exc:
        print(f"Failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        return print_check_report(network)

    if args.max_transfers is not None and args.max_transfers < 0:
        print("--max_transfers must be a non-negative integer", file=sys.stderr)
        return 2

    preferred = parse_line_preference(args.line_preference)
    known_lines = set(network.all_lines())
    for line in preferred:
        if line not in known_lines:
            print(f"Warning: line preference '{line}' is not a known line", file=sys.stderr)

    try:
        config = PathfindingConfig(
            mode=args.mode,
            max_transfers=args.max_transfers,
            preferred_lines=preferred,
        )
    except ValueError as exc:
        print(f"Invalid configuration: {exc}", file=sys.stderr)
        return 2

    print("Beijing Subway fare calculator. Enter 'Starting Station; Ending Station'"
          " (or 'quit' to exit).")

    while True:
        try:
            raw = input("Query> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_WORDS:
            break

        try:
            start_input, end_input = parse_query(text)
            start, end = resolve_stations(network, start_input, end_input)
            summary = run_query(network, start, end, config)
            output = path_report.format_report(summary, args.format)
        except QueryError as exc:
            print(f"Error: {exc}")
            continue
        except Exception as exc:  # defensive: never crash the continuous loop
            print(f"Unexpected error while processing query: {exc}")
            continue

        print(output)
        if args.output_file:
            try:
                write_output_file(args.output_file, output)
            except OSError as exc:
                print(f"Error: could not write output file: {exc}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
