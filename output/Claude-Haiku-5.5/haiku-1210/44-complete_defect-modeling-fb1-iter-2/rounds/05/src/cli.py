"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import sys
from typing import List, Optional

import data_loader
from data_integrity import check_data_integrity, format_report
from models import SubwayNetwork
from pathfinding import (MODE_SHORTEST_DISTANCE, VALID_MODES, PathfindingConfig,
                         ShortestPath)
from reporting import RouteResult, build_route_result, export_report, format_json, format_text

INPUT_FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"
QUIT_COMMANDS = ("quit", "exit", "q")


class QueryInputError(Exception):
    """Raised when the query text is malformed or logically invalid."""


class StationNotFoundError(Exception):
    """Raised when a station name does not match any official station."""


class PathNotFoundError(Exception):
    """Raised when no route exists under the current settings."""


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description="Beijing Subway fare calculation system")
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file")
    parser.add_argument("--format", choices=("text", "json"), default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=VALID_MODES, default=MODE_SHORTEST_DISTANCE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=int, default=None,
                        help="maximum number of allowed transfers")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line name, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser.parse_args(argv)


def parse_query(text: str):
    """Split 'Starting Station; Ending Station' into two stripped names."""
    if ";" not in text:
        raise QueryInputError(INPUT_FORMAT_MESSAGE)
    parts = text.split(";")
    if len(parts) != 2:
        raise QueryInputError(INPUT_FORMAT_MESSAGE)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise QueryInputError(INPUT_FORMAT_MESSAGE)
    return start, end


def resolve_station(network: SubwayNetwork, raw_name: str, role: str) -> str:
    """Map a user-typed name to an official station name.

    Exact matches are preferred; otherwise a unique case-insensitive match is used.
    """
    if network.has_station(raw_name):
        return raw_name
    folded = raw_name.casefold()
    matches = [name for name in network.station_names() if name.casefold() == folded]
    if len(matches) == 1:
        return matches[0]
    raise StationNotFoundError(
        f"{role} station '{raw_name}' does not exist, please check the station name")


def run_query(network: SubwayNetwork, start: str, end: str,
              config: PathfindingConfig) -> RouteResult:
    """Compute the route between two official station names."""
    source = network.get_number(start)
    target = network.get_number(end)
    finder = ShortestPath(network.graph, source, config)
    if not finder.has_path(target):
        raise PathNotFoundError(f"No route found from '{start}' to '{end}' under the current settings")
    numbers, edges = finder.path_with_edges(target)
    stations = [network.get_name(n) for n in numbers]
    return build_route_result(network, config, stations, edges)


def answer_query(network: SubwayNetwork, text: str, config: PathfindingConfig) -> RouteResult:
    """Validate a raw query string and compute its route."""
    raw_start, raw_end = parse_query(text)
    start = resolve_station(network, raw_start, "Starting")
    end = resolve_station(network, raw_end, "Ending")
    if start == end:
        raise QueryInputError("Starting station cannot be the same as the ending station")
    return run_query(network, start, end, config)


def main(argv: Optional[List[str]] = None) -> int:
    """Run the CLI. Returns the process exit code."""
    args = parse_args(argv)

    try:
        data = data_loader.load_subway_data()
    except data_loader.DataLoadError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    network = SubwayNetwork.from_data(data)

    if args.check_data:
        report = check_data_integrity(data, network)
        print(format_report(report))
        return 0 if report.passed else 1

    if args.max_transfers is not None and args.max_transfers < 0:
        print("Error: --max_transfers must be a non-negative integer", file=sys.stderr)
        return 2

    preferred = [args.line_preference] if args.line_preference else []
    if args.line_preference and args.line_preference not in network.line_names():
        print(f"Warning: line preference '{args.line_preference}' is not a known line",
              file=sys.stderr)
    try:
        config = PathfindingConfig(args.mode, args.max_transfers, preferred)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    for warning in network.load_warnings:
        print(f"Warning: {warning}", file=sys.stderr)

    print("Beijing Subway Fare Calculation System")
    print("Enter 'Starting Station; Ending Station' (type 'quit' to exit).")

    while True:
        try:
            raw = input("Query> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        text = raw.strip()
        if not text:
            continue
        if text.lower() in QUIT_COMMANDS:
            break

        try:
            result = answer_query(network, text, config)
        except (QueryInputError, StationNotFoundError, PathNotFoundError) as exc:
            print(f"Error: {exc}")
            continue
        except Exception as exc:  # path or fare calculation failure
            print(f"Error: calculation failed ({exc})")
            continue

        content = format_json(result) if args.format == "json" else format_text(result)
        print(content)

        if args.output_file:
            try:
                export_report(content, args.output_file)
                print(f"Result written to {args.output_file}")
            except OSError as exc:
                print(f"Error: cannot write output file ({exc})")
    return 0
