"""Command-line interface: argument parsing, input validation and the continuous query loop."""

import argparse
import sys

from src.data_loader import DataLoadError
from src.integrity import DataIntegrityChecker
from src.network import SubwayNetwork
from src.pathfinding import (
    MODE_SHORTEST_DISTANCE,
    VALID_MODES,
    PathfindingConfig,
    ShortestPath,
)
from src.reporting import build_route, export_report, render_report, summarize

EXIT_COMMANDS = ("q", "quit", "exit")
FORMAT_CHOICES = ("text", "json")
FORMAT_ERROR = "Input format incorrect, please use 'Starting Station; Ending Station' format"


class QueryError(Exception):
    """A user-facing error raised while handling a single query."""


def build_parser() -> argparse.ArgumentParser:
    """Create the argument parser for the program."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (shortest path and fare query).")
    parser.add_argument("--output_file", default=None,
                        help="export each query result to this file (overwritten per query)")
    parser.add_argument("--format", dest="output_format", choices=FORMAT_CHOICES, default="text",
                        help="output format: text or json (default: text)")
    parser.add_argument("--mode", choices=VALID_MODES, default=MODE_SHORTEST_DISTANCE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line(s), e.g. 'Line 1' (comma separated for several)")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser


def parse_line_preference(value) -> list:
    """Split a comma separated line preference string into a list of line names."""
    if not value:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]


def parse_query(text: str):
    """Split 'Starting Station; Ending Station' into two raw station names.

    Raises:
        QueryError: If the input does not contain exactly one semicolon with two non-empty parts.
    """
    parts = text.split(";")
    if len(parts) != 2:
        raise QueryError(FORMAT_ERROR)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise QueryError(FORMAT_ERROR)
    return start, end


def process_query(network: SubwayNetwork, text: str, config: PathfindingConfig,
                  fmt: str, output_file=None) -> str:
    """Validate one query, compute the route and fare, and return the rendered report.

    Raises:
        QueryError: On any input, path or fare error (with a user-facing message).
    """
    start_raw, end_raw = parse_query(text)

    start = network.standardize_station_name(start_raw)
    if start is None:
        raise QueryError(f"Starting station '{start_raw}' does not exist, please check the station name")
    end = network.standardize_station_name(end_raw)
    if end is None:
        raise QueryError(f"Ending station '{end_raw}' does not exist, please check the station name")
    if start == end:
        raise QueryError("Starting station cannot be the same as the ending station")

    try:
        searcher = ShortestPath(network.graph, network.number_of(start), config)
        stations, edges = searcher.path_with_edges(network.number_of(end))
    except Exception as exc:  # defensive: any algorithm failure becomes a user error
        raise QueryError(f"Path calculation failed: {exc}") from exc
    if not stations:
        raise QueryError(f"No route found from '{start}' to '{end}' under the current constraints")

    try:
        route = build_route(network, stations, edges)
        summarize(route)  # validates fare calculation before rendering
    except Exception as exc:
        raise QueryError(f"Fare calculation failed: {exc}") from exc

    query = {
        "start": start,
        "end": end,
        "mode": config.mode,
        "max_transfers": config.max_transfers,
        "line_preference": ", ".join(config.preferred_lines) if config.preferred_lines else None,
    }
    try:
        content = render_report(fmt, query, route)
    except ValueError as exc:
        raise QueryError(str(exc)) from exc

    if output_file:
        try:
            export_report(content, output_file)
        except OSError as exc:
            raise QueryError(f"cannot write output file '{output_file}': {exc}") from exc
    return content


def run_interactive(network: SubwayNetwork, config: PathfindingConfig, fmt: str,
                    output_file=None, input_func=input, output=None) -> None:
    """Run the continuous query loop until the user quits or input ends."""
    out = output or sys.stdout
    print("Beijing Subway fare query. Enter 'Starting Station; Ending Station' "
          "(or 'q' to quit).", file=out)
    while True:
        try:
            text = input_func("> ")
        except (EOFError, KeyboardInterrupt):
            print(file=out)
            break
        if not text.strip():
            continue
        if text.strip().lower() in EXIT_COMMANDS:
            break
        try:
            content = process_query(network, text, config, fmt, output_file)
        except QueryError as exc:
            print(f"Error: {exc}", file=out)
            continue
        print(content, file=out)
        if output_file:
            print(f"Result written to {output_file}", file=out)


def main(argv=None) -> int:
    """Program entry point. Returns the process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        network = SubwayNetwork()
    except (DataLoadError, KeyError, TypeError, ValueError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        checker = DataIntegrityChecker(network)
        passed = checker.run_all()
        print(checker.report())
        return 0 if passed else 1

    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")

    preferred = parse_line_preference(args.line_preference)
    known_lines = set(network.line_names())
    for line in preferred:
        if line not in known_lines:
            print(f"Warning: line preference '{line}' is not a known line", file=sys.stderr)

    try:
        config = PathfindingConfig(mode=args.mode, max_transfers=args.max_transfers,
                                   preferred_lines=preferred)
    except ValueError as exc:
        parser.error(str(exc))

    run_interactive(network, config, args.output_format, args.output_file)
    return 0
