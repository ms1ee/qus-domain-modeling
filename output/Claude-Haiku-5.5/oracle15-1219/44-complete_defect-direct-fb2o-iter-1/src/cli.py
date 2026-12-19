"""
Command-line interface for the Beijing Subway fare calculation system.

Runs an interactive loop accepting queries of the form
``Starting Station; Ending Station`` until the user types ``quit``.
"""

import argparse

from data_loader import DATA_FILE_PATH, DataLoadError, build_network, load_subway_data
from data_manager import run_integrity_check
from path_report import build_summary, format_json, format_text, write_output
from pathfinding import (
    MODE_SHORTEST_DISTANCE,
    VALID_MODES,
    PathfindingConfig,
    PathNotFoundError,
    ShortestPath,
)


FORMAT_HINT = "Input format incorrect, please use 'Starting Station; Ending Station' format"
EXIT_WORDS = ("quit", "exit", "q")


class QueryError(Exception):
    """Raised for user-facing errors in a single query."""


def build_arg_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (command line)."
    )
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file")
    parser.add_argument("--format", choices=("text", "json"), default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=VALID_MODES, default=MODE_SHORTEST_DISTANCE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line name, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser


def parse_query_input(text):
    """Split a query into ``(start, end)`` raw names.

    Raises:
        QueryError: if the format is not ``Start; End``.
    """
    parts = text.split(";")
    if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
        raise QueryError(FORMAT_HINT)
    return parts[0], parts[1]


def resolve_station(name, station_to_number):
    """Return the official station name matching ``name`` or None.

    Matching ignores surrounding whitespace, repeated spaces and letter case.
    """
    cleaned = " ".join(name.split())
    if not cleaned:
        return None
    if cleaned in station_to_number:
        return cleaned
    key = cleaned.lower().replace(" ", "")
    for official in station_to_number:
        if official.lower().replace(" ", "") == key:
            return official
    return None


class QuerySession:
    """Holds the network and query settings for a series of queries."""

    def __init__(self, graph, station_to_number, number_to_name, config, output_format):
        self.graph = graph
        self.station_to_number = station_to_number
        self.number_to_name = number_to_name
        self.config = config
        self.output_format = output_format

    def run(self, text):
        """Process one query string and return the rendered report.

        Raises:
            QueryError: for any user-facing problem with the query.
        """
        start_raw, end_raw = parse_query_input(text)

        start = resolve_station(start_raw, self.station_to_number)
        if start is None:
            raise QueryError(
                f"Starting station '{start_raw.strip()}' does not exist, please check the station name")
        end = resolve_station(end_raw, self.station_to_number)
        if end is None:
            raise QueryError(
                f"Ending station '{end_raw.strip()}' does not exist, please check the station name")
        if start == end:
            raise QueryError("Starting station cannot be the same as the ending station")

        src = self.station_to_number[start]
        dst = self.station_to_number[end]
        try:
            sp = ShortestPath(self.graph, src, self.config)
            nodes, edges = sp.path_with_edges(dst)
            transfer_count = sp.get_transfer_count(dst)
        except PathNotFoundError:
            raise QueryError(
                f"No route found from '{start}' to '{end}' under the current settings")
        except ValueError as exc:
            raise QueryError(f"Path calculation failed: {exc}")

        try:
            summary = build_summary(start, end, nodes, edges, self.number_to_name,
                                    transfer_count, self.config)
        except (ValueError, KeyError, TypeError) as exc:
            raise QueryError(f"Fare calculation failed: {exc}")

        if self.output_format == "json":
            return format_json(summary)
        return format_text(summary)


def main(argv=None):
    """Entry point. Returns a process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")

    try:
        data = load_subway_data(DATA_FILE_PATH)
    except (OSError, DataLoadError) as exc:
        print(f"Error: failed to load subway data: {exc}")
        return 1

    if args.check_data:
        issues = run_integrity_check(data)
        if not issues:
            print("Data integrity check passed.")
            return 0
        for issue in issues:
            print(issue)
        has_error = any(i.startswith("ERROR") for i in issues)
        print("Data integrity check finished with errors." if has_error
              else "Data integrity check finished with warnings only.")
        return 1 if has_error else 0

    try:
        graph, station_to_number, number_to_name = build_network(data)
    except (KeyError, TypeError, ValueError) as exc:
        print(f"Error: failed to build subway network: {exc}")
        return 1

    preferred = [args.line_preference] if args.line_preference else []
    config = PathfindingConfig(mode=args.mode, max_transfers=args.max_transfers,
                               preferred_lines=preferred)
    try:
        config.validate()
    except ValueError as exc:
        print(f"Error: {exc}")
        return 1

    if preferred and preferred[0] not in graph.lines():
        print(f"Warning: line '{preferred[0]}' is not a known subway line.")

    session = QuerySession(graph, station_to_number, number_to_name, config, args.format)

    print("Beijing Subway Fare Calculator")
    print("Enter a query as 'Starting Station; Ending Station' (type 'quit' to exit).")

    while True:
        try:
            line = input("> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break

        text = line.strip()
        if not text:
            continue
        if text.lower() in EXIT_WORDS:
            break

        try:
            report = session.run(text)
        except QueryError as exc:
            print(f"Error: {exc}")
            continue
        except Exception as exc:  # last-resort guard to keep the session alive
            print(f"Error: unexpected failure while processing query: {exc}")
            continue

        print(report)

        if args.output_file:
            try:
                write_output(report, args.output_file)
            except OSError as exc:
                print(f"Error: could not write output file: {exc}")

    return 0
