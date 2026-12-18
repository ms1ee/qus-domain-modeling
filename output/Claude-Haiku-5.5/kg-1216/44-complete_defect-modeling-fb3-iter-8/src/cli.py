"""Command-line interface for the Beijing Subway fare calculation system.

Usage examples::

    python -m src
    python -m src --mode least_transfer --max_transfers 2 --format json
    python -m src --line_preference "Line 1" --output_file results.txt
    python -m src --check_data

Inside the interactive session, enter queries in the form
``Starting Station; Ending Station`` and type ``quit`` to exit.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass, field
from typing import Callable, List, Optional, Sequence, Tuple

from .data_manager import DataManager
from .errors import (
    FareCalculationError,
    InputFormatError,
    InvalidQueryError,
    PathCalculationError,
    RouteNotFoundError,
    StationNotFoundError,
    SubwayError,
)
from .pathfinding import MODE_SHORTEST_DISTANCE, VALID_MODES, PathfindingConfig
from .report_generator import (
    FORMAT_JSON,
    FORMAT_TEXT,
    render_integrity_report,
    make_report,
    write_report,
)
from .route_planner import plan_route
from .models import Report
from .subway_network import SubwayNetwork

INPUT_FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"
EXIT_WORDS = ("quit", "exit", "q")
FORMAT_CHOICES = (FORMAT_TEXT, FORMAT_JSON)


@dataclass
class CommandLineOptions:
    """Parsed command-line options."""

    output_file: Optional[str] = None
    format: str = FORMAT_TEXT
    mode: str = MODE_SHORTEST_DISTANCE
    max_transfers: Optional[int] = None
    line_preference: List[str] = field(default_factory=list)
    check_data: bool = False


def _non_negative_int(value: str) -> int:
    """argparse type: a non-negative integer."""
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid integer value: {value!r}") from exc
    if number < 0:
        raise argparse.ArgumentTypeError("value must not be negative")
    return number


def build_arg_parser() -> argparse.ArgumentParser:
    """Create the argument parser."""
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description="Beijing Subway fare calculation system (shortest path + fare).",
    )
    parser.add_argument("--output_file", default=None,
                        help="append query results to this file")
    parser.add_argument("--format", choices=FORMAT_CHOICES, default=FORMAT_TEXT,
                        help="output format: text or json (default: text)")
    parser.add_argument("--mode", choices=VALID_MODES, default=MODE_SHORTEST_DISTANCE,
                        help="path query mode (default: shortest_distance)")
    parser.add_argument("--max_transfers", type=_non_negative_int, default=None,
                        help="maximum number of line changes allowed")
    parser.add_argument("--line_preference", default=None,
                        help='preferred line(s), e.g. "Line 1" or "Line 1,Line 2"')
    parser.add_argument("--check_data", action="store_true",
                        help="run the data integrity check and exit")
    return parser


def parse_query_text(text: str) -> Tuple[str, str]:
    """Split a query of the form 'Starting Station; Ending Station'.

    Raises:
        InputFormatError: If the separator is missing or a name is empty.
    """
    if text.count(";") != 1:
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    start, end = (part.strip() for part in text.split(";"))
    if not start or not end:
        raise InputFormatError(INPUT_FORMAT_MESSAGE)
    return start, end


def validate_stations(network: SubwayNetwork, start_input: str,
                      end_input: str) -> Tuple[str, str]:
    """Standardize both station names and check the query logic.

    Raises:
        StationNotFoundError: If a station name is unknown.
        InvalidQueryError: If start and end are the same station.
    """
    start = network.standardize_station_name(start_input)
    if start is None:
        raise StationNotFoundError(
            f"Starting station '{start_input}' does not exist, please check the station name")
    end = network.standardize_station_name(end_input)
    if end is None:
        raise StationNotFoundError(
            f"Ending station '{end_input}' does not exist, please check the station name")
    if start == end:
        raise InvalidQueryError("Starting station cannot be the same as the ending station")
    return start, end


def parse_line_preference(value: Optional[str]) -> List[str]:
    """Split a comma-separated line preference string into line names."""
    if not value:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]


def answer_query(dm: DataManager, query_text: str, config: PathfindingConfig,
                 fmt: str) -> Report:
    """Validate a query text, compute the route and render it.

    Raises:
        SubwayError: Any of the error types describing the failing stage.
    """
    start_input, end_input = parse_query_text(query_text)
    start, end = validate_stations(dm.network, start_input, end_input)
    route = plan_route(dm.network, start, end, config)
    return make_report(route, fmt)


def _error_category(exc: Exception) -> str:
    """Return the label used when printing an error of the given type."""
    if isinstance(exc, InputFormatError):
        return "Input error"
    if isinstance(exc, (StationNotFoundError, InvalidQueryError)):
        return "Validation error"
    if isinstance(exc, RouteNotFoundError):
        return "Route error"
    if isinstance(exc, PathCalculationError):
        return "Path calculation error"
    if isinstance(exc, FareCalculationError):
        return "Fare calculation error"
    return "Error"


def run_interactive(dm: DataManager, options: CommandLineOptions,
                    config: PathfindingConfig,
                    input_func: Callable[[str], str] = input,
                    output_func: Callable[[str], None] = print) -> int:
    """Run the continuous query loop until the user quits.

    Returns:
        Process exit code (0 on normal termination).
    """
    output_func("Beijing Subway fare calculator")
    output_func(f"Mode: {config.mode} | max transfers: "
                f"{config.max_transfers if config.max_transfers is not None else 'unlimited'} | "
                f"preferred lines: {', '.join(config.preferred_lines) or 'none'} | "
                f"format: {options.format}")
    output_func("Enter a query as 'Starting Station; Ending Station' (or 'quit' to exit).")

    while True:
        try:
            raw = input_func("Query> ")
        except (EOFError, KeyboardInterrupt):
            output_func("")
            break

        text = raw.strip()
        if not text:
            continue
        if text.lower() in EXIT_WORDS:
            break

        try:
            report = answer_query(dm, text, config, options.format)
        except SubwayError as exc:
            output_func(f"{_error_category(exc)}: {exc}")
            continue
        except Exception as exc:  # defensive: never let a query crash the session
            output_func(f"Unexpected error: {exc}")
            continue

        output_func(report.content)

        if options.output_file:
            try:
                path = write_report(report, options.output_file)
                output_func(f"Result appended to {path}")
            except OSError as exc:
                output_func(f"Error: could not write output file: {exc}")

    output_func("Goodbye.")
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Program entry point. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    options = CommandLineOptions(
        output_file=args.output_file,
        format=args.format,
        mode=args.mode,
        max_transfers=args.max_transfers,
        line_preference=parse_line_preference(args.line_preference),
        check_data=args.check_data,
    )

    try:
        dm = DataManager()
    except SubwayError as exc:
        print(f"Failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if options.check_data:
        integrity = dm.check_integrity()
        print(render_integrity_report(integrity))
        return 0 if integrity.passed else 1

    known_lines = dm.network.line_names()
    unknown = [line for line in options.line_preference if line not in known_lines]
    if unknown:
        print(f"Warning: unknown line(s) in --line_preference: {', '.join(unknown)}")

    try:
        config = PathfindingConfig(mode=options.mode,
                                   max_transfers=options.max_transfers,
                                   preferred_lines=options.line_preference)
    except ValueError as exc:
        parser.error(str(exc))
        return 2

    return run_interactive(dm, options, config)


if __name__ == "__main__":
    sys.exit(main())
