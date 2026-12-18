"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import re
import sys

from data_loader import DATA_FILE_PATH, DataLoadError, load_subway_data
from integrity import check_network, format_integrity_report
from network import SubwayNetwork, UnknownStationError
from pathfinding import MODE_SHORTEST_DISTANCE, VALID_MODES, PathfindingConfig
from query_service import RouteNotFoundError, query_route
from report import format_json_report, format_text_report, write_report

# Separators accepted between the two station names (ASCII and full-width).
SEPARATOR_PATTERN = re.compile(r"[;,\uff1b\uff0c]")
EXIT_COMMANDS = ("q", "quit", "exit")
HELP_COMMANDS = ("h", "help", "?")

HELP_TEXT = (
    "Enter a query in the form 'Starting Station; Ending Station'.\n"
    "Separators ';' and ',' are both accepted.\n"
    "Type 'help' for this message, 'quit' to exit."
)


class QueryError(Exception):
    """User-facing error produced while handling a query."""


def parse_query_text(text):
    """Split 'Starting Station; Ending Station' into two stripped names.

    Raises:
        QueryError: If the input does not contain exactly two non-empty names.
    """
    parts = SEPARATOR_PATTERN.split(text)
    if len(parts) != 2:
        raise QueryError("Input format incorrect, please use 'Starting Station; Ending Station' format")
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise QueryError("Input format incorrect, please use 'Starting Station; Ending Station' format")
    return start, end


def parse_line_preference(value):
    """Convert a line preference string (comma-separated) into a list of line names."""
    if not value:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]


def build_parser():
    """Build the argument parser for the command-line interface."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation and optimal route query system.")
    parser.add_argument("--output_file", default=None,
                        help="write the query result to this file instead of the console")
    parser.add_argument("--format", dest="format", choices=["text", "json"], default="text",
                        help="output format: text or json (default: text)")
    parser.add_argument("--mode", choices=list(VALID_MODES), default=MODE_SHORTEST_DISTANCE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line name, e.g. 'Line 1' (comma-separated for several)")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser


def _resolve_endpoint(network, text, role):
    """Resolve one station name; returns (official name, optional note)."""
    try:
        official, fuzzy = network.resolve_station(text)
    except UnknownStationError:
        raise QueryError(f"{role} station '{text}' does not exist, please check the station name")
    note = None
    if fuzzy:
        note = f"Note: {role.lower()} station '{text}' was matched to the nearest station '{official}'."
    return official, note


def run_query(network, text, args):
    """Execute one query and return (RouteResult, notes).

    Raises:
        QueryError: For any user-facing input, station, logic or path error.
    """
    start_text, end_text = parse_query_text(text)
    start, start_note = _resolve_endpoint(network, start_text, "Starting")
    end, end_note = _resolve_endpoint(network, end_text, "Ending")
    notes = [note for note in (start_note, end_note) if note]
    if start == end:
        raise QueryError("Starting station cannot be the same as the ending station")
    try:
        config = PathfindingConfig(
            mode=args.mode,
            max_transfers=args.max_transfers,
            preferred_lines=parse_line_preference(args.line_preference),
        )
    except ValueError as exc:
        raise QueryError(str(exc))
    try:
        route = query_route(network, start, end, config, line_preference=args.line_preference)
    except RouteNotFoundError as exc:
        raise QueryError(str(exc))
    except (ValueError, UnknownStationError) as exc:
        raise QueryError(f"Path calculation error: {exc}")
    return route, notes


def emit_route(route, args, output=print):
    """Print the report to the console or write it to the output file."""
    content = format_json_report(route) if args.format == "json" else format_text_report(route)
    if args.output_file:
        try:
            write_report(content, args.output_file)
        except OSError as exc:
            output(f"Error: cannot write output file '{args.output_file}': {exc}")
            return
        output(f"Report written to {args.output_file}")
    else:
        output(content)


def run_interactive(network, args, input_func=input, output=print):
    """Continuous query loop; returns 0 when the user exits."""
    output("Beijing Subway fare query. " + HELP_TEXT)
    while True:
        try:
            text = input_func("Query> ")
        except (EOFError, KeyboardInterrupt):
            output("")
            break
        text = text.strip()
        if not text:
            continue
        lowered = text.lower()
        if lowered in EXIT_COMMANDS:
            break
        if lowered in HELP_COMMANDS:
            output(HELP_TEXT)
            continue
        try:
            route, notes = run_query(network, text, args)
        except QueryError as exc:
            output(f"Error: {exc}")
            continue
        except Exception as exc:  # defensive: keep the session alive
            output(f"Unexpected error during query: {exc}")
            continue
        for note in notes:
            output(note)
        emit_route(route, args, output)
    output("Goodbye.")
    return 0


def main(argv=None):
    """Program entry point. Returns the process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")

    try:
        data = load_subway_data(DATA_FILE_PATH)
    except DataLoadError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    network = SubwayNetwork(data)

    if args.check_data:
        report = check_network(network)
        print(format_integrity_report(report))
        return 0 if report.passed else 1

    return run_interactive(network, args)
