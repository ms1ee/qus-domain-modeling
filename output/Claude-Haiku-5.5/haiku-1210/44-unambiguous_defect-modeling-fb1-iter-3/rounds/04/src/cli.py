"""Command-line interface for the Beijing Subway fare calculator."""

import argparse
import re
import sys
from typing import List, Optional, Tuple

from data_loader import DataLoadError
from data_manager import DataManager
from pathfinding import (
    MODE_COMPREHENSIVE,
    VALID_MODES,
    PathfindingConfig,
    PathNotFoundError,
    ShortestPath,
)
from reporter import FORMAT_JSON, FORMAT_TEXT, build_report
from route import Route, build_route
from subway_network import SubwayNetwork

EXIT_COMMANDS = ("q", "quit", "exit")
# Accepted separators between the starting and ending station (ASCII and full-width).
SEPARATOR_PATTERN = re.compile(r"[,;，；]")
REPORT_SEPARATOR = "-" * 60


class QueryError(Exception):
    """Base class for errors that are reported to the user without stopping the program."""


class InputFormatError(QueryError):
    """The query text does not match 'Starting Station; Ending Station'."""


class StationLookupError(QueryError):
    """A station name does not exist in the network."""


class LogicError(QueryError):
    """The query is logically invalid (e.g. identical start and end stations)."""


class CalculationError(QueryError):
    """Path, fare or output computation failed."""


def build_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="subway_fare",
        description="Beijing Subway fare calculator with optimal path search.",
    )
    parser.add_argument(
        "--output_file",
        default=None,
        help="append each query result to this file (JSON results are written as JSON Lines)",
    )
    parser.add_argument(
        "--format",
        dest="format",
        choices=(FORMAT_TEXT, FORMAT_JSON),
        default=FORMAT_TEXT,
        help="report format: text or json (default: text)",
    )
    parser.add_argument(
        "--mode",
        choices=VALID_MODES,
        default=MODE_COMPREHENSIVE,
        help="path query mode (default: comprehensive)",
    )
    parser.add_argument(
        "--max_transfers",
        type=int,
        default=None,
        help="maximum number of line changes allowed",
    )
    parser.add_argument(
        "--line_preference",
        default=None,
        help="preferred line, e.g. 'Line 1'; riding other lines is penalized",
    )
    parser.add_argument(
        "--check_data",
        action="store_true",
        help="run the data integrity check and exit",
    )
    return parser


def parse_query(text: str) -> Tuple[str, str]:
    """Split user input of the form 'Starting Station; Ending Station'.

    Raises:
        InputFormatError: if the input does not contain exactly two non-empty parts.
    """
    parts = [part.strip() for part in SEPARATOR_PATTERN.split(text)]
    if len(parts) != 2 or not all(parts):
        raise InputFormatError(
            "Input format incorrect, please use 'Starting Station; Ending Station' format"
        )
    return parts[0], parts[1]


def lookup_station(network: SubwayNetwork, raw_name: str, role: str) -> str:
    """Resolve user input to an official station name.

    Args:
        network: the subway network.
        raw_name: name as typed by the user.
        role: "Starting" or "Ending", used in the error message.

    Raises:
        StationLookupError: if the station does not exist.
    """
    official = network.resolve_station(raw_name)
    if official is None:
        raise StationLookupError(
            f"{role} station '{raw_name}' does not exist, please check the station name"
        )
    return official


def answer_query(network: SubwayNetwork, text: str, config: PathfindingConfig) -> Route:
    """Validate a query, compute the optimal route and return it.

    Raises:
        QueryError: subclasses describe input, station, logic and calculation failures.
    """
    origin_raw, destination_raw = parse_query(text)
    origin = lookup_station(network, origin_raw, "Starting")
    destination = lookup_station(network, destination_raw, "Ending")
    if origin == destination:
        raise LogicError("Starting station cannot be the same as the ending station")

    try:
        source_id = network.station_number(origin)
        target_id = network.station_number(destination)
        search = ShortestPath(network.graph, source_id, config)
        nodes, edges = search.path_with_edges(target_id)
    except PathNotFoundError as exc:
        raise CalculationError(str(exc)) from exc
    except (KeyError, ValueError) as exc:
        raise CalculationError(f"Path calculation failed: {exc}") from exc

    try:
        return build_route(network, nodes, edges, config.mode)
    except (ValueError, ArithmeticError) as exc:
        raise CalculationError(f"Fare calculation failed: {exc}") from exc


def _append_to_file(path: str, content: str, fmt: str) -> None:
    try:
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(content + "\n")
            if fmt == FORMAT_TEXT:
                handle.write(REPORT_SEPARATOR + "\n")
    except OSError as exc:
        raise CalculationError(f"Cannot write output file '{path}': {exc}") from exc


def process_query(network: SubwayNetwork, text: str, config: PathfindingConfig,
                  fmt: str, output_file: Optional[str]) -> str:
    """Run one query end to end and return the console report.

    Raises:
        QueryError: for any user-facing failure.
    """
    route = answer_query(network, text, config)
    query_info = {
        "origin": route.origin,
        "destination": route.destination,
        "mode": config.mode,
        "max_transfers": config.max_transfers,
        "line_preference": config.preferred_lines[0] if config.preferred_lines else None,
    }
    try:
        console_report = build_report(route, query_info, fmt)
        if output_file:
            file_report = build_report(route, query_info, fmt, indent=None)
            _append_to_file(output_file, file_report.content, fmt)
    except ValueError as exc:
        raise CalculationError(f"Report generation failed: {exc}") from exc
    return console_report.content


def run_interactive(network: SubwayNetwork, config: PathfindingConfig, fmt: str,
                    output_file: Optional[str], input_func=input, output_func=print) -> int:
    """Read queries until the user quits or input ends. Returns the process exit code."""
    output_func("Beijing Subway fare calculator.")
    output_func("Enter 'Starting Station; Ending Station' to query, or 'quit' to exit.")
    while True:
        try:
            text = input_func("> ")
        except (EOFError, KeyboardInterrupt):
            output_func("")
            break
        text = (text or "").strip()
        if not text:
            continue
        if text.lower() in EXIT_COMMANDS:
            break
        try:
            content = process_query(network, text, config, fmt, output_file)
        except QueryError as exc:
            output_func(f"Error: {exc}")
            continue
        except Exception as exc:  # last-resort guard so one bad query never ends the session
            output_func(f"Error: unexpected failure while processing the query ({exc})")
            continue
        output_func(content)
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point. Returns the process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        manager = DataManager()
    except (DataLoadError, KeyError, TypeError, ValueError) as exc:
        print(f"Error: cannot load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        report = manager.check_integrity()
        print(report.render())
        return 0 if report.passed else 1

    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")

    network = manager.network
    preferred: List[str] = []
    if args.line_preference:
        official_line = network.resolve_line(args.line_preference)
        if official_line is None:
            available = ", ".join(network.line_names())
            parser.error(
                f"Unknown line preference '{args.line_preference}'. Available lines: {available}"
            )
        preferred = [official_line]

    config = PathfindingConfig(
        mode=args.mode,
        max_transfers=args.max_transfers,
        preferred_lines=preferred,
    )
    return run_interactive(network, config, args.format, args.output_file)
