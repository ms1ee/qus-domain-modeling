"""Command-line interface: argument parsing, the continuous query loop,
input validation and multi-level error handling."""

import argparse
import re
import sys
from typing import List, Optional, Tuple

from data_loader import load_subway_data
from data_manager import build_graph, check_data, resolve_station_name
from models import Graph
from pathfinding import (
    MODE_SHORTEST_DISTANCE,
    VALID_MODES,
    PathfindingConfig,
    ShortestPath,
    build_route,
)
from reporting import build_report, write_report

QUERY_SEPARATORS = re.compile(r"[;,；，]")
EXIT_COMMANDS = {"quit", "exit", "q"}


class InputFormatError(ValueError):
    """Raised when a query line does not follow the 'Start; End' format."""


def _non_negative_int(value: str) -> int:
    """argparse type for non-negative integers."""
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid integer value: {value!r}") from exc
    if number < 0:
        raise argparse.ArgumentTypeError("value must be non-negative")
    return number


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (interactive CLI)."
    )
    parser.add_argument("--output_file", default=None,
                        help="export the latest query result to this file")
    parser.add_argument("--format", choices=["text", "json"], default="text",
                        help="output format (default: text)")
    parser.add_argument("--mode", choices=list(VALID_MODES), default=MODE_SHORTEST_DISTANCE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=_non_negative_int, default=None,
                        help="maximum number of transfers allowed")
    parser.add_argument("--line_preference", default=None,
                        help="preferred line name, e.g. 'Line 1'")
    parser.add_argument("--check_data", action="store_true",
                        help="run data integrity checks and exit")
    return parser.parse_args(argv)


def parse_query(text: str) -> Tuple[str, str]:
    """Split a query of the form 'Starting Station; Ending Station'.

    Both ';' and ',' (including full-width variants) are accepted as separators.

    Raises:
        InputFormatError: If the input does not contain exactly two non-empty parts.
    """
    stripped = text.strip()
    if not stripped:
        raise InputFormatError("Input is empty, please use 'Starting Station; Ending Station' format")
    parts = [part.strip() for part in QUERY_SEPARATORS.split(stripped)]
    if len(parts) != 2 or not all(parts):
        raise InputFormatError("Input format incorrect, please use 'Starting Station; Ending Station' format")
    return parts[0], parts[1]


def _run_query(
    text: str,
    graph: Graph,
    station_names: List[str],
    config: PathfindingConfig,
    args: argparse.Namespace,
) -> None:
    """Process one query line and print the result or an error message."""
    try:
        start_raw, end_raw = parse_query(text)
    except InputFormatError as exc:
        print(f"Error: {exc}")
        return

    start, start_exact = resolve_station_name(start_raw, station_names)
    end, end_exact = resolve_station_name(end_raw, station_names)
    if not start_exact:
        print(f"Notice: starting station '{start_raw}' matched to '{start}'")
    if not end_exact:
        print(f"Notice: ending station '{end_raw}' matched to '{end}'")
    if start == end:
        print("Error: Starting station cannot be the same as the ending station")
        return

    source_id = graph.station_to_number[start]
    target_id = graph.station_to_number[end]

    try:
        shortest = ShortestPath(graph, source_id, config)
    except Exception as exc:  # defensive: path calculation must never crash the loop
        print(f"Error: path calculation failed: {exc}")
        return
    if not shortest.has_path(target_id):
        print(f"No route found from '{start}' to '{end}' under the current constraints.")
        return

    try:
        route = build_route(graph, shortest, target_id)
    except Exception as exc:  # fare or summary failure
        print(f"Error: fare calculation failed: {exc}")
        return

    try:
        content = build_report(route, start, end, config.mode, args.format)
    except Exception as exc:
        print(f"Error: failed to format result: {exc}")
        return

    print(content)
    if args.output_file:
        try:
            written = write_report(content, args.output_file)
            print(f"Result exported to {written}")
        except OSError as exc:
            print(f"Error: failed to write output file: {exc}")


def run(argv: Optional[List[str]] = None) -> int:
    """Program entry: parse arguments, then run the continuous query loop.

    Returns:
        Process exit code (0 on success, 1 on fatal errors).
    """
    args = parse_args(argv)

    try:
        data = load_subway_data()
    except (OSError, ValueError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        errors, warnings = check_data(data)
        for message in warnings:
            print(f"Warning: {message}")
        for message in errors:
            print(f"Error: {message}")
        if errors:
            print(f"Data check failed with {len(errors)} error(s) and {len(warnings)} warning(s).")
            return 1
        print(f"Data check passed with {len(warnings)} warning(s).")
        return 0

    try:
        graph = build_graph(data)
    except (KeyError, TypeError, ValueError) as exc:
        print(f"Error: failed to build subway network: {exc}", file=sys.stderr)
        return 1

    station_names = sorted(graph.station_to_number)
    preferred = [args.line_preference.strip()] if args.line_preference else []
    known_lines = {line for lines in graph.station_lines.values() for line in lines}
    for line in preferred:
        if line not in known_lines:
            print(f"Warning: preferred line '{line}' is not a known line")

    try:
        config = PathfindingConfig(args.mode, args.max_transfers, preferred)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print("Beijing Subway Fare Calculator")
    print(f"Mode: {config.mode}"
          + (f", max transfers: {config.max_transfers}" if config.max_transfers is not None else "")
          + (f", preferred line: {preferred[0]}" if preferred else ""))
    print("Enter 'Starting Station; Ending Station' (or 'quit' to exit).")

    while True:
        try:
            raw = input("> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_COMMANDS:
            break
        _run_query(text, graph, station_names, config, args)
    return 0
