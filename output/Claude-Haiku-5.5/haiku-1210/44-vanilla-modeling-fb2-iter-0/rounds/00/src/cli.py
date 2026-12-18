"""Command-line interface for the Beijing Subway fare calculation system."""

import argparse
import sys
from typing import List, Optional, Tuple

from data_manager import DataManager, check_integrity
from models import SubwayNetwork
from pathfinding import MODE_SHORTEST_DISTANCE, VALID_MODES, PathfindingConfig, PathNotFoundError
from route_report import (
    build_route,
    format_json_report,
    format_text_report,
    summarize_route,
    write_report_file,
)

EXIT_COMMANDS = {"quit", "exit", "q"}
FORMAT_ERROR_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"


class QueryInputError(Exception):
    """Raised when user input is invalid."""


class QueryExecutionError(Exception):
    """Raised when a valid query cannot be answered."""


def parse_arguments(argv: Optional[List[str]] = None) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description="Beijing Subway fare calculation system")
    parser.add_argument(
        "--output_file",
        default=None,
        help="export each query result to this file (the file is overwritten by each query)",
    )
    parser.add_argument("--format", choices=("text", "json"), default="text", help="output format")
    parser.add_argument(
        "--mode",
        choices=VALID_MODES,
        default=MODE_SHORTEST_DISTANCE,
        help="path query mode",
    )
    parser.add_argument("--max_transfers", type=int, default=None, help="maximum number of transfers")
    parser.add_argument(
        "--line_preference",
        default=None,
        help="preferred line(s), e.g. 'Line 1' or a comma-separated list",
    )
    parser.add_argument(
        "--check_data",
        action="store_true",
        help="run the data integrity check and exit",
    )
    return parser.parse_args(argv)


def build_config(args: argparse.Namespace) -> PathfindingConfig:
    """Create a ``PathfindingConfig`` from parsed arguments."""
    preferred: List[str] = []
    if args.line_preference:
        preferred = [item.strip() for item in args.line_preference.split(",") if item.strip()]
    return PathfindingConfig(mode=args.mode, max_transfers=args.max_transfers, preferred_lines=preferred)


def parse_query(text: str, network: SubwayNetwork) -> Tuple[str, str]:
    """Validate a 'Starting Station; Ending Station' query and return official station names.

    Raises:
        QueryInputError: On format, existence or logical validation errors.
    """
    normalized = (text or "").replace("\uff1b", ";").strip()
    if normalized.count(";") != 1:
        raise QueryInputError(FORMAT_ERROR_MESSAGE)
    raw_start, raw_end = (part.strip() for part in normalized.split(";"))
    if not raw_start or not raw_end:
        raise QueryInputError(FORMAT_ERROR_MESSAGE)

    start = network.resolve_station_name(raw_start)
    if start is None:
        raise QueryInputError(f"Starting station '{raw_start}' does not exist, please check the station name")
    end = network.resolve_station_name(raw_end)
    if end is None:
        raise QueryInputError(f"Ending station '{raw_end}' does not exist, please check the station name")
    if start == end:
        raise QueryInputError("Starting station cannot be the same as the ending station")
    return start, end


def execute_query(
    network: SubwayNetwork,
    start: str,
    end: str,
    config: PathfindingConfig,
    output_format: str,
) -> str:
    """Compute the route and fare and render the report.

    Raises:
        QueryExecutionError: If path calculation or fare calculation fails.
    """
    try:
        route = build_route(network, start, end, config)
    except PathNotFoundError as exc:
        raise QueryExecutionError(str(exc)) from exc
    except Exception as exc:  # defensive: unexpected path calculation failure
        raise QueryExecutionError(f"path calculation failed: {exc}") from exc

    try:
        summary = summarize_route(route)
    except Exception as exc:  # defensive: unexpected fare calculation failure
        raise QueryExecutionError(f"fare calculation failed: {exc}") from exc

    if output_format == "json":
        return format_json_report(route, summary)
    return format_text_report(route, summary)


def _print_error(message: str) -> None:
    print(f"Error: {message}", file=sys.stderr)


def main(argv: Optional[List[str]] = None) -> int:
    """Run the CLI. Returns the process exit code."""
    args = parse_arguments(argv)

    try:
        config = build_config(args)
    except ValueError as exc:
        _print_error(str(exc))
        return 2

    manager = DataManager()
    try:
        network = manager.load()
    except (OSError, ValueError) as exc:
        _print_error(f"failed to load subway data: {exc}")
        return 1

    if args.check_data:
        report = check_integrity(network)
        print(report.format_report())
        return 0 if report.ok else 1

    for warning in network.load_warnings:
        print(f"Warning: {warning}", file=sys.stderr)

    print("Beijing Subway fare calculation system")
    print(f"Mode: {config.mode}" + (f", max transfers: {config.max_transfers}" if config.max_transfers is not None else ""))
    print("Enter a query as 'Starting Station; Ending Station' (or 'quit' to exit).")

    while True:
        try:
            text = input("> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        text = text.strip()
        if not text:
            continue
        if text.lower() in EXIT_COMMANDS:
            break

        try:
            start, end = parse_query(text, network)
        except QueryInputError as exc:
            _print_error(str(exc))
            continue

        try:
            content = execute_query(network, start, end, config, args.format)
        except QueryExecutionError as exc:
            _print_error(str(exc))
            continue

        print(content)

        if args.output_file:
            try:
                saved = write_report_file(content, args.output_file)
                print(f"Result exported to {saved}")
            except OSError as exc:
                _print_error(f"failed to write output file: {exc}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
