"""Command-line interface for the Beijing Subway fare calculation system."""

from __future__ import annotations

import argparse
import sys
from typing import Optional, Sequence

from data_loader import DATA_FILE_PATH, load_subway_data
from data_manager import check_data_integrity
from network import SubwayNetwork
from path_report import PathReport, ReportError, build_report, format_report, write_report
from pathfinding import MODE_SHORTEST_DISTANCE, VALID_MODES, PathfindingConfig, ShortestPath

EXIT_COMMANDS = ("q", "quit", "exit")


class QueryError(Exception):
    """A user-facing error raised while processing a query."""


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (CLI).",
    )
    parser.add_argument(
        "--output_file",
        default=None,
        help="append each query result to this file",
    )
    parser.add_argument(
        "--format",
        choices=["text", "json"],
        default="text",
        help="output format (default: text)",
    )
    parser.add_argument(
        "--mode",
        choices=list(VALID_MODES),
        default=MODE_SHORTEST_DISTANCE,
        help="path query mode (default: shortest_distance)",
    )
    parser.add_argument(
        "--max_transfers",
        type=int,
        default=None,
        help="maximum number of transfers allowed",
    )
    parser.add_argument(
        "--line_preference",
        default=None,
        help="preferred line, e.g. 'Line 1' (comma-separate multiple lines)",
    )
    parser.add_argument(
        "--check_data",
        action="store_true",
        help="run the data integrity check and exit",
    )
    return parser.parse_args(argv)


def parse_query(text: str) -> tuple[str, str]:
    """Split a 'Starting Station; Ending Station' input line.

    Raises:
        QueryError: If the input does not match the expected format.
    """
    normalized = text.strip().replace("；", ";")
    parts = normalized.split(";")
    if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
        raise QueryError("Input format incorrect, please use 'Starting Station; Ending Station' format")
    return parts[0].strip(), parts[1].strip()


def resolve_stations(network: SubwayNetwork, start_raw: str, end_raw: str) -> tuple[str, str]:
    """Validate station names and the logical constraints of a query.

    Raises:
        QueryError: If a station does not exist or start equals end.
    """
    start = network.resolve_station_name(start_raw)
    if start is None:
        raise QueryError(f"Starting station '{start_raw}' does not exist, please check the station name")
    end = network.resolve_station_name(end_raw)
    if end is None:
        raise QueryError(f"Ending station '{end_raw}' does not exist, please check the station name")
    if start == end:
        raise QueryError("Starting station cannot be the same as the ending station")
    return start, end


def run_query(network: SubwayNetwork, start: str, end: str, config: PathfindingConfig) -> PathReport:
    """Compute the route between two official station names and build its report.

    Raises:
        QueryError: If path calculation or fare calculation fails, or no route exists.
    """
    source = network.station_to_number[start]
    target = network.station_to_number[end]
    try:
        search = ShortestPath(network.graph, source, config)
    except ValueError as exc:
        raise QueryError(f"Path calculation failed: {exc}") from exc

    nodes, edges = search.path_with_edges(target)
    if not nodes:
        raise QueryError(
            f"No route found from '{start}' to '{end}' under the current settings "
            "(check --max_transfers and --line_preference)"
        )
    try:
        return build_report(network, nodes, edges, start, end, config.mode)
    except ReportError as exc:
        raise QueryError(f"Fare calculation failed: {exc}") from exc


def _print_banner(config: PathfindingConfig, output_file: Optional[str]) -> None:
    print("Beijing Subway Fare Calculation System")
    print(f"Mode: {config.mode}" + (f", max transfers: {config.max_transfers}" if config.max_transfers is not None else ""))
    if config.preferred_lines:
        print(f"Preferred lines: {', '.join(config.preferred_lines)}")
    if output_file:
        print(f"Results are also written to: {output_file}")
    print("Enter a query as 'Starting Station; Ending Station' (or 'q' to quit).")


def _query_loop(network: SubwayNetwork, config: PathfindingConfig, output_format: str, output_file: Optional[str]) -> int:
    """Run the interactive continuous query loop."""
    while True:
        try:
            raw = input("Query> ")
        except (EOFError, KeyboardInterrupt):
            print()
            return 0

        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_COMMANDS:
            return 0

        try:
            start_raw, end_raw = parse_query(text)
            start, end = resolve_stations(network, start_raw, end_raw)
            report = run_query(network, start, end, config)
            output = format_report(report, output_format)
        except QueryError as exc:
            print(f"Error: {exc}")
            continue
        except Exception as exc:  # defensive: keep the session alive
            print(f"Unexpected error while processing the query: {exc}")
            continue

        print(output)
        if output_file:
            try:
                write_report(output, output_file)
            except OSError as exc:
                print(f"Error: could not write output file: {exc}")


def main(argv: Optional[Sequence[str]] = None) -> int:
    """CLI entry point. Returns the process exit code."""
    args = parse_args(argv)

    if args.max_transfers is not None and args.max_transfers < 0:
        print("Error: --max_transfers must be a non-negative integer", file=sys.stderr)
        return 2

    try:
        data = load_subway_data(DATA_FILE_PATH)
        network = SubwayNetwork.from_data(data)
    except (OSError, ValueError, KeyError) as exc:
        print(f"Error: failed to load subway data from {DATA_FILE_PATH}: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        report = check_data_integrity(network)
        print(report.format())
        return 0 if report.is_ok() else 1

    preferred = [item.strip() for item in args.line_preference.split(",") if item.strip()] if args.line_preference else []
    try:
        config = PathfindingConfig(mode=args.mode, max_transfers=args.max_transfers, preferred_lines=preferred)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    _print_banner(config, args.output_file)
    return _query_loop(network, config, args.format, args.output_file)
