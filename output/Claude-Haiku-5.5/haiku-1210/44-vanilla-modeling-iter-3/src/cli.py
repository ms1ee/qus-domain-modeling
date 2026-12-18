"""Command-line interface for the Beijing Subway fare calculator.

Supports an interactive continuous query loop with input validation and
error handling, optional file export, and a ``--check_data`` mode.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Callable, Optional, Sequence

from .data_loader import DATA_FILE_PATH, load_subway_data
from .integrity import DataIntegrityChecker, format_integrity_report
from .models import SubwayNetwork
from .pathfinding import (
    MODE_SHORTEST_DISTANCE,
    VALID_MODES,
    PathfindingConfig,
    find_route,
)
from .report import FORMAT_TEXT, Report, SUPPORTED_FORMATS, render_report

SEPARATOR = ";"
EXIT_WORDS = {"quit", "exit", "q"}


class QueryError(Exception):
    """Base class for user-facing query errors."""


class InputFormatError(QueryError):
    """Raised when the query string is not 'Starting Station; Ending Station'."""


class StationNotFoundError(QueryError):
    """Raised when a station name does not match any known station."""


class QueryLogicError(QueryError):
    """Raised for logically invalid queries (e.g. identical endpoints)."""


class NoRouteError(QueryError):
    """Raised when no route satisfies the configuration."""


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description="Beijing Subway fare calculation system (CLI).",
    )
    parser.add_argument(
        "--output_file",
        default=None,
        help="Export each query result to this file (overwritten per query).",
    )
    parser.add_argument(
        "--format",
        choices=list(SUPPORTED_FORMATS),
        default=FORMAT_TEXT,
        help="Output format: text or json.",
    )
    parser.add_argument(
        "--mode",
        choices=list(VALID_MODES),
        default=MODE_SHORTEST_DISTANCE,
        help="Path query mode.",
    )
    parser.add_argument(
        "--max_transfers",
        type=int,
        default=None,
        help="Maximum number of transfers allowed.",
    )
    parser.add_argument(
        "--line_preference",
        default=None,
        help='Preferred line, e.g. "Line 1".',
    )
    parser.add_argument(
        "--check_data",
        action="store_true",
        help="Run the data integrity check and exit.",
    )
    args = parser.parse_args(argv)
    if args.max_transfers is not None and args.max_transfers < 0:
        parser.error("--max_transfers must be non-negative")
    return args


def parse_query(text: str) -> tuple[str, str]:
    """Split 'Starting Station; Ending Station' into its two parts.

    Accepts both ASCII and full-width semicolons.

    Raises:
        InputFormatError: If the input does not contain exactly two non-empty parts.
    """
    parts = text.replace("；", SEPARATOR).split(SEPARATOR)
    if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
        raise InputFormatError(
            "Input format incorrect, please use 'Starting Station; Ending Station' format"
        )
    return parts[0].strip(), parts[1].strip()


def resolve_stations(network: SubwayNetwork, start_raw: str, end_raw: str) -> tuple[str, str]:
    """Validate and standardize both station names.

    Raises:
        StationNotFoundError: If a station does not exist.
        QueryLogicError: If both stations are the same.
    """
    start = network.resolve_station(start_raw)
    if start is None:
        raise StationNotFoundError(
            f"Starting station '{start_raw}' does not exist, please check the station name"
        )
    end = network.resolve_station(end_raw)
    if end is None:
        raise StationNotFoundError(
            f"Ending station '{end_raw}' does not exist, please check the station name"
        )
    if start == end:
        raise QueryLogicError("Starting station cannot be the same as the ending station")
    return start, end


def build_config(args: argparse.Namespace, network: SubwayNetwork) -> PathfindingConfig:
    """Create a PathfindingConfig from command-line arguments.

    Raises:
        QueryLogicError: If the line preference does not match any line.
    """
    preferred: list[str] = []
    if args.line_preference:
        resolved = network.resolve_line(args.line_preference)
        if resolved is None:
            raise QueryLogicError(f"Line preference '{args.line_preference}' does not exist")
        preferred = [resolved]
    return PathfindingConfig(
        mode=args.mode,
        max_transfers=args.max_transfers,
        preferred_lines=preferred,
    )


def run_query(
    network: SubwayNetwork,
    start_raw: str,
    end_raw: str,
    config: PathfindingConfig,
    fmt: str,
    line_preference: Optional[str] = None,
) -> Report:
    """Validate a query, compute the route and render the report.

    Raises:
        QueryError: For any user-facing problem with the query.
    """
    start, end = resolve_stations(network, start_raw, end_raw)
    path = find_route(network, start, end, config)
    if path is None:
        raise NoRouteError(f"No route found between '{start}' and '{end}' with the given constraints")
    query_info = {
        "start": start,
        "end": end,
        "mode": config.mode,
        "max_transfers": config.max_transfers,
        "line_preference": line_preference,
    }
    return render_report(path, query_info, fmt)


def write_output(file_path: str, content: str) -> None:
    """Write report content to a file (UTF-8), reporting failures to stderr."""
    try:
        with open(file_path, "w", encoding="utf-8") as handle:
            handle.write(content + "\n")
    except OSError as exc:
        print(f"Error: could not write output file '{file_path}': {exc}", file=sys.stderr)


def run_interactive(
    network: SubwayNetwork,
    config: PathfindingConfig,
    fmt: str,
    output_file: Optional[str],
    line_preference: Optional[str] = None,
    input_func: Callable[[str], str] = input,
    output: Callable[[str], None] = print,
) -> int:
    """Run the continuous query loop until the user quits.

    Returns:
        Number of successfully answered queries.
    """
    answered = 0
    output("Beijing Subway fare calculator. Enter 'Starting Station; Ending Station'"
           " (or 'quit' to exit).")
    while True:
        try:
            raw = input_func("> ")
        except (EOFError, KeyboardInterrupt):
            output("")
            break
        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_WORDS:
            break
        try:
            start_raw, end_raw = parse_query(text)
            report = run_query(network, start_raw, end_raw, config, fmt, line_preference)
        except QueryError as exc:
            output(f"Error: {exc}")
            continue
        except Exception as exc:  # defensive: never let one query kill the session
            output(f"Error: unexpected failure while calculating the route: {exc}")
            continue
        output(report.content)
        if output_file:
            write_output(output_file, report.content)
        answered += 1
    return answered


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Program entry point. Returns the process exit code."""
    args = parse_args(argv)
    try:
        data = load_subway_data(DATA_FILE_PATH)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"Error: could not load subway data: {exc}", file=sys.stderr)
        return 1

    network = SubwayNetwork.from_data(data, DATA_FILE_PATH)

    if args.check_data:
        report = DataIntegrityChecker(network).run()
        print(format_integrity_report(report))
        return 0 if report.ok else 1

    try:
        config = build_config(args, network)
    except QueryError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    run_interactive(
        network,
        config,
        args.format,
        args.output_file,
        line_preference=args.line_preference,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
