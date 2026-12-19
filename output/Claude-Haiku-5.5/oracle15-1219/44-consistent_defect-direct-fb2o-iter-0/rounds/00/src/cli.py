"""Command-line interface for the Beijing Subway fare calculation system.

Supports interactive, continuous queries of the form
'Starting Station; Ending Station', command-line options for output format,
path mode, transfer limit, line preference, output file and data checking.
"""

import argparse
import sys

from data_checker import format_check_report, run_integrity_checks
from data_loader import DataLoadError, load_subway_data
from network import StationNotFoundError, SubwayNetwork
from path_report import RouteError, compute_route, format_route, to_json_text
from pathfinding import PathfindingConfig

EXIT_COMMANDS = ("q", "quit", "exit")
SEPARATORS = (";", "；", ",", "，")
PROMPT = "Enter query as 'Starting Station; Ending Station' (or 'quit' to exit): "
FORMAT_ERROR = "Input format incorrect, please use 'Starting Station; Ending Station' format"


class QueryError(Exception):
    """Raised for user-facing query errors (input, station or route problems)."""


def parse_query(text):
    """Split a query line into (starting station, ending station).

    The first separator found (';', full-width ';', ',' or full-width ',')
    divides the two station names.

    Raises:
        QueryError: If the input does not contain exactly two non-empty parts.
    """
    positions = [(text.index(sep), sep) for sep in SEPARATORS if sep in text]
    if not positions:
        raise QueryError(FORMAT_ERROR)
    _, separator = min(positions)
    parts = text.split(separator)
    if len(parts) != 2:
        raise QueryError(FORMAT_ERROR)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise QueryError(FORMAT_ERROR)
    return start, end


def _resolve_station(network, raw, role):
    """Standardize a station name and return (official name, notice or None)."""
    try:
        name, exact = network.resolve_station(raw)
    except StationNotFoundError as exc:
        raise QueryError(
            f"{role} station '{raw}' does not exist, please check the station name"
        ) from exc
    notice = None
    if not exact:
        notice = f"Note: '{raw}' is not an official station name, matched to nearest station '{name}'"
    return name, notice


def handle_query(network, text, config, fmt):
    """Process one query line.

    Returns:
        tuple: (RouteInfo, formatted content for stdout, list of notices).

    Raises:
        QueryError: With a user-facing message when the query cannot be answered.
    """
    start_raw, end_raw = parse_query(text)
    start, start_notice = _resolve_station(network, start_raw, "Starting")
    end, end_notice = _resolve_station(network, end_raw, "Ending")
    notices = [note for note in (start_notice, end_notice) if note]
    if start == end:
        raise QueryError("Starting station cannot be the same as the ending station")
    try:
        route = compute_route(network, start, end, config)
    except RouteError as exc:
        raise QueryError(str(exc)) from exc
    content = format_route(route, fmt)
    return route, content, notices


def _append_to_file(path, route, fmt):
    """Append one query result to the output file (JSON is written as JSON Lines)."""
    if fmt == "json":
        body = to_json_text(route, indent=None)
    else:
        body = format_route(route, "text")
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(body + "\n\n")


def run_query_loop(network, config, args, input_func=input):
    """Run continuous query cycles until the user quits or input ends."""
    print("Beijing Subway fare calculator. Enter queries, or 'quit' to exit.")
    while True:
        try:
            raw = input_func(PROMPT)
        except (EOFError, KeyboardInterrupt):
            print()
            break
        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_COMMANDS:
            break
        try:
            route, content, notices = handle_query(network, text, config, args.format)
        except QueryError as exc:
            print(f"Error: {exc}")
            continue
        except Exception as exc:  # last-resort guard so the loop keeps running
            print(f"Error: unexpected failure while calculating the route ({exc})")
            continue
        for note in notices:
            print(note)
        print(content)
        if args.output_file:
            try:
                _append_to_file(args.output_file, route, args.format)
            except OSError as exc:
                print(f"Error: cannot write output file: {exc}")
            else:
                print(f"Result appended to {args.output_file}")
    return 0


def build_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation and optimal route query tool."
    )
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file")
    parser.add_argument("--format", choices=("text", "json"), default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=PathfindingConfig.VALID_MODES,
                        default=PathfindingConfig.MODE_SHORTEST_DISTANCE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line(s), comma separated, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run data integrity check and exit")
    return parser


def build_config(args, network):
    """Create a PathfindingConfig from parsed arguments.

    Returns:
        tuple: (PathfindingConfig, list of preferred line names not in the network).

    Raises:
        ValueError: If an argument value is invalid.
    """
    preferred = []
    if args.line_preference:
        preferred = [item.strip() for item in args.line_preference.split(",") if item.strip()]
    config = PathfindingConfig(
        mode=args.mode,
        max_transfers=args.max_transfers,
        preferred_lines=preferred,
    )
    known = set(network.line_names())
    unknown = [line for line in preferred if line not in known]
    return config, unknown


def main(argv=None, input_func=input):
    """Entry point of the CLI.

    Args:
        argv: Optional argument list (defaults to sys.argv[1:]).
        input_func: Input function (injectable for testing and piping).

    Returns:
        int: Process exit code.
    """
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        network = SubwayNetwork(load_subway_data())
    except (DataLoadError, KeyError, TypeError, ValueError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        errors, warnings = run_integrity_checks(network)
        print(format_check_report(errors, warnings))
        return 1 if errors else 0

    try:
        config, unknown = build_config(args, network)
    except ValueError as exc:
        print(f"Error: invalid argument: {exc}", file=sys.stderr)
        return 2
    for line in unknown:
        print(f"Warning: line '{line}' is not in the network", file=sys.stderr)

    return run_query_loop(network, config, args, input_func)
