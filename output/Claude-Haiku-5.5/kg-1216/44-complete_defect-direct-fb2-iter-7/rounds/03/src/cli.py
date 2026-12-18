"""Command-line interface for the Beijing Subway fare calculation system.

Usage examples:
    python src/main.py
    python src/main.py --mode least_transfer --format json
    python src/main.py --max_transfers 1 --line_preference "Line 1"
    python src/main.py --output_file results.txt
    python src/main.py --check_data

At the interactive prompt enter a query in the form
    Starting Station; Ending Station
and type 'quit' to exit. When --output_file is given, results are appended to
that file: text blocks for --format text, and one JSON object per line
(JSON Lines) for --format json.
"""

import argparse
import sys

from data_checker import check_data_integrity
from data_loader import DATA_FILE_PATH, load_subway_data
from models import SubwayDataError, SubwayNetwork
from path_report import build_report, render_json, render_text
from pathfinding import MODES, NoRouteError, PathfindingConfig, find_route

FORMAT_ERROR_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"
SAME_STATION_MESSAGE = "Starting station cannot be the same as the ending station"
PROMPT = "Enter query as 'Starting Station; Ending Station' (or 'quit' to exit): "
EXIT_COMMANDS = ("quit", "exit", "q")
SEPARATOR = ";"


class QueryError(Exception):
    """A user-facing error for a single query (bad input, unknown station, no route, ...)."""


def build_arg_parser():
    """Create the argument parser for the command-line options."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (shortest path and fare query)."
    )
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file")
    parser.add_argument("--format", dest="output_format", choices=("text", "json"), default="text",
                        help="output format: text or json (default: text)")
    parser.add_argument("--mode", choices=MODES, default="shortest_distance",
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line(s), e.g. 'Line 1' or 'Line 1,Line 2'")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser


def parse_line_preference(value):
    """Split a comma-separated line preference string into a list of line names."""
    if not value:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]


def parse_query(text):
    """Split a query 'Start; End' into its raw station names.

    Raises:
        QueryError: if the input does not contain exactly one ';' separator
            or either side is empty.
    """
    if text.count(SEPARATOR) != 1:
        raise QueryError(FORMAT_ERROR_MESSAGE)
    start, end = (part.strip() for part in text.split(SEPARATOR))
    if not start or not end:
        raise QueryError(FORMAT_ERROR_MESSAGE)
    return start, end


def resolve_station(network, raw_name, role):
    """Standardise a station name to its official form.

    Args:
        role: "Starting" or "Ending", used in the error message.

    Raises:
        QueryError: if the station does not exist.
    """
    canonical = network.find_station(raw_name)
    if canonical is None:
        raise QueryError(f"{role} station '{raw_name}' does not exist, please check the station name")
    return canonical


def validate_query(network, text):
    """Validate a raw query line and return the official (start, end) names.

    Raises:
        QueryError: on format, station-name or logic errors.
    """
    raw_start, raw_end = parse_query(text)
    start = resolve_station(network, raw_start, "Starting")
    end = resolve_station(network, raw_end, "Ending")
    if start == end:
        raise QueryError(SAME_STATION_MESSAGE)
    return start, end


def process_query(network, start, end, config):
    """Compute the route and build the report for a validated query.

    Raises:
        QueryError: if no route exists, path calculation fails, or the fare
            calculation fails.
    """
    try:
        route = find_route(network, start, end, config)
    except NoRouteError as exc:
        raise QueryError(str(exc)) from exc
    except (ValueError, KeyError, SubwayDataError) as exc:
        raise QueryError(f"path calculation failed: {exc}") from exc

    try:
        return build_report(start, end, config, route.stations, route.edges,
                            network.graph.station_lines)
    except (TypeError, ValueError, ArithmeticError) as exc:
        raise QueryError(f"fare calculation failed: {exc}") from exc


def render_output(report, output_format):
    """Render a report in the requested format for console display."""
    if output_format == "json":
        return render_json(report)
    return render_text(report)


def append_to_file(path, report, output_format):
    """Append a report to the output file (text block or JSON line)."""
    if output_format == "json":
        content = render_json(report, compact=True)
    else:
        content = render_text(report)
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(content + "\n\n")


def run_data_check():
    """Run the integrity check on the dataset file and return an exit code."""
    try:
        data = load_subway_data()
    except (OSError, ValueError) as exc:
        print(f"Failed to read subway data from {DATA_FILE_PATH}: {exc}", file=sys.stderr)
        return 1
    report = check_data_integrity(data)
    print(report.render())
    return 0 if report.ok else 1


def run_interactive(network, config, output_format, output_file):
    """Run the continuous query loop until the user quits or input ends.

    Returns:
        Process exit code (0 on normal exit).
    """
    print("Beijing Subway fare query system. Type 'quit' to exit.")
    while True:
        try:
            line = input(PROMPT)
        except (EOFError, KeyboardInterrupt):
            print()
            return 0

        text = line.strip()
        if not text:
            continue
        if text.lower() in EXIT_COMMANDS:
            return 0

        try:
            start, end = validate_query(network, text)
            report = process_query(network, start, end, config)
            output = render_output(report, output_format)
        except QueryError as exc:
            print(f"Error: {exc}")
            continue
        except Exception as exc:  # last-resort guard so one bad query never ends the session
            print(f"Error: unexpected failure while processing the query: {exc}")
            continue

        print(output)
        if output_file:
            try:
                append_to_file(output_file, report, output_format)
            except OSError as exc:
                print(f"Warning: could not write to '{output_file}': {exc}", file=sys.stderr)


def main(argv=None):
    """Entry point. Parses arguments and runs the requested mode.

    Returns:
        Process exit code.
    """
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if args.check_data:
        return run_data_check()

    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")

    try:
        data = load_subway_data()
        network = SubwayNetwork(data)
    except (OSError, ValueError, KeyError, TypeError, SubwayDataError) as exc:
        print(f"Failed to load subway data: {exc}", file=sys.stderr)
        return 1

    preferences = parse_line_preference(args.line_preference)
    known_lines = set(network.line_names())
    for line in preferences:
        if line not in known_lines:
            print(f"Warning: line preference '{line}' is not a known line", file=sys.stderr)

    try:
        config = PathfindingConfig(mode=args.mode, max_transfers=args.max_transfers,
                                   preferred_lines=preferences)
    except ValueError as exc:
        parser.error(str(exc))

    print(f"Loaded {len(network.station_names())} stations on {len(network.line_names())} lines.")
    return run_interactive(network, config, args.output_format, args.output_file)
