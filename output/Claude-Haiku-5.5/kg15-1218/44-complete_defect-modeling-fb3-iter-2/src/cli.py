"""Command-line interface for the Beijing Subway fare calculation system.

Handles argument parsing, real-time input validation, continuous query
processing, output rendering (console and file) and multi-level error handling.
"""

import argparse
import sys
from dataclasses import dataclass, field
from typing import Callable, List, Optional, Tuple

from data_loader import DATA_FILE_PATH
from data_manager import DataManager
from integrity_checker import IntegrityChecker
from models import Query
from network import SubwayNetwork
from pathfinding import (
    MODE_COMPREHENSIVE,
    MODE_LEAST_TRANSFER,
    MODE_SHORTEST_DISTANCE,
    MODES,
    PathfindingConfig,
    PathNotFoundError,
)
from report import render_report, write_report
from route_planner import RouteError, plan_route

FORMAT_ERROR_MESSAGE = (
    "Input format incorrect, please use 'Starting Station; Ending Station' format"
)
EXIT_WORDS = ("quit", "exit", "q")


class QueryInputError(Exception):
    """Raised when a user query is malformed or refers to unknown stations."""


@dataclass
class QueryOptions:
    """Options applied to every query in a session."""

    mode: str = MODE_SHORTEST_DISTANCE
    max_transfers: Optional[int] = None
    preferred_lines: List[str] = field(default_factory=list)
    output_format: str = "text"
    output_file: Optional[str] = None


def build_parser() -> argparse.ArgumentParser:
    """Create the argument parser for the CLI."""
    parser = argparse.ArgumentParser(
        description="Beijing Subway fare calculation system (Dijkstra-based)."
    )
    parser.add_argument(
        "--output_file",
        default=None,
        help="Export the latest query result to this file.",
    )
    parser.add_argument(
        "--format",
        choices=["text", "json"],
        default="text",
        help="Output format: text or json (default: text).",
    )
    parser.add_argument(
        "--mode",
        choices=list(MODES),
        default=MODE_SHORTEST_DISTANCE,
        help="Path query mode (default: shortest_distance).",
    )
    parser.add_argument(
        "--max_transfers",
        type=int,
        default=None,
        help="Maximum number of allowed transfers (default: unlimited).",
    )
    parser.add_argument(
        "--line_preference",
        default=None,
        help="Preferred line(s), e.g. \"Line 1\" or comma-separated list.",
    )
    parser.add_argument(
        "--check_data",
        action="store_true",
        help="Run data integrity check and exit.",
    )
    return parser


def parse_query_text(text: str) -> Tuple[str, str]:
    """Split 'Starting Station; Ending Station' into its two parts.

    Raises:
        QueryInputError: if the format is wrong.
    """
    parts = text.split(";")
    if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
        raise QueryInputError(FORMAT_ERROR_MESSAGE)
    return parts[0].strip(), parts[1].strip()


def resolve_station(network: SubwayNetwork, raw_name: str, role: str) -> str:
    """Standardize a station name against the official station list.

    Args:
        network: The loaded subway network.
        raw_name: User-entered station name.
        role: "Starting" or "Ending" (used in error messages).

    Returns:
        The canonical station name.

    Raises:
        QueryInputError: if the station does not exist.
    """
    canonical = network.standardize_name(raw_name)
    if canonical is None:
        message = (
            f"{role} station '{raw_name}' does not exist, "
            "please check the station name"
        )
        suggestions = network.suggest_names(raw_name)
        if suggestions:
            message += f". Did you mean: {', '.join(suggestions)}?"
        raise QueryInputError(message)
    return canonical


def parse_line_preference(value: Optional[str]) -> List[str]:
    """Parse a comma-separated line preference string into a list."""
    if not value:
        return []
    return [item.strip() for item in value.split(",") if item.strip()]


def answer_query(network: SubwayNetwork, text: str, options: QueryOptions):
    """Validate a raw query string, compute the route and build the Query record.

    Returns:
        Tuple of (Route, Query).

    Raises:
        QueryInputError: for format, station-name or logic errors.
        RouteError / PathNotFoundError: when no route can be computed.
    """
    raw_start, raw_end = parse_query_text(text)
    start = resolve_station(network, raw_start, "Starting")
    end = resolve_station(network, raw_end, "Ending")
    if start == end:
        raise QueryInputError("Starting station cannot be the same as the ending station")

    config = PathfindingConfig(
        mode=options.mode,
        max_transfers=options.max_transfers,
        preferred_lines=options.preferred_lines,
    )
    route = plan_route(network, start, end, config)
    query = Query(
        start_station=start,
        end_station=end,
        mode=options.mode,
        max_transfers=options.max_transfers,
        line_preference=", ".join(options.preferred_lines) if options.preferred_lines else None,
    )
    return route, query


def run_query_loop(
    network: SubwayNetwork,
    options: QueryOptions,
    input_func: Callable[[str], str] = input,
    output_func: Callable[[str], None] = print,
) -> int:
    """Run the continuous query loop until the user quits or input ends.

    Returns:
        Process exit code (0 on normal termination).
    """
    prompt = "Enter 'Starting Station; Ending Station' (or 'quit' to exit): "
    while True:
        try:
            raw = input_func(prompt)
        except (EOFError, KeyboardInterrupt):
            output_func("")
            break

        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_WORDS:
            break

        try:
            route, query = answer_query(network, text, options)
        except QueryInputError as exc:
            output_func(f"Error: {exc}")
            continue
        except (RouteError, PathNotFoundError) as exc:
            output_func(f"Error: {exc}")
            continue
        except Exception as exc:  # Defensive: unexpected path calculation failure
            output_func(f"Error: path calculation failed ({exc})")
            continue

        try:
            content = render_report(route, query, options.output_format)
        except Exception as exc:  # Defensive: report generation failure
            output_func(f"Error: failed to generate report ({exc})")
            continue

        output_func(content)

        if options.output_file:
            try:
                write_report(content, options.output_file)
                output_func(f"Result exported to {options.output_file}")
            except OSError as exc:
                output_func(f"Error: could not write output file ({exc})")
    return 0


def run_integrity_check(data: dict) -> int:
    """Run the data integrity check, print the findings and return an exit code."""
    checker = IntegrityChecker(data)
    valid = checker.run()
    print("Data integrity check")
    print("-" * 40)
    if checker.errors:
        print(f"Errors ({len(checker.errors)}):")
        for item in checker.errors:
            print(f"  - {item}")
    if checker.warnings:
        print(f"Warnings ({len(checker.warnings)}):")
        for item in checker.warnings:
            print(f"  - {item}")
    if valid:
        print("Result: PASSED")
    else:
        print("Result: FAILED")
    return 0 if valid else 1


def main(argv: Optional[List[str]] = None) -> int:
    """CLI entry point. Returns the process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be a non-negative integer")

    manager = DataManager(DATA_FILE_PATH)
    try:
        manager.load()
    except (OSError, ValueError) as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        return run_integrity_check(manager.data)

    try:
        network = manager.build_network()
    except Exception as exc:
        print(f"Error: failed to build subway network: {exc}", file=sys.stderr)
        return 1

    preferred = parse_line_preference(args.line_preference)
    known_lines = set(network.line_names())
    unknown = [line for line in preferred if line not in known_lines]
    if unknown:
        print(
            f"Error: unknown line(s) in --line_preference: {', '.join(unknown)}",
            file=sys.stderr,
        )
        return 2

    try:
        PathfindingConfig(
            mode=args.mode,
            max_transfers=args.max_transfers,
            preferred_lines=preferred,
        )
    except ValueError as exc:
        parser.error(str(exc))

    options = QueryOptions(
        mode=args.mode,
        max_transfers=args.max_transfers,
        preferred_lines=preferred,
        output_format=args.format,
        output_file=args.output_file,
    )
    print("Beijing Subway Fare Calculation System")
    print(f"Loaded {network.graph.node_count} stations and {network.graph.edge_count} connections.")
    return run_query_loop(network, options)
